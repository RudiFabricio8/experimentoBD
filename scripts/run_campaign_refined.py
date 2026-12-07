from __future__ import annotations
import argparse, csv, json, platform, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNNER = ROOT / "scripts" / "benchmark_runner_formal.py"
RESULTS = ROOT / "results" / "raw" / "formal_refined"
LOGS = RESULTS / "logs"
SUMMARY = RESULTS / "benchmark_results.csv"
CAMPAIGN_LOG = RESULTS / "campaign_log.csv"
EXPECTED_CASES = 162
CACHE_COMMAND = [
    "docker", "run", "--rm", "--privileged", "--pid=host",
    "--entrypoint", "sh", "mongo:8.0.34", "-c",
    "sync; echo 3 > /proc/sys/vm/drop_caches",
]

def load_summary():
    if not SUMMARY.exists():
        return []
    with SUMMARY.open("r", newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def key(row):
    q = row.get("query")
    return (row.get("engine"), q, row.get("profile"), str(row.get("concurrency")),
            str(row.get("repetition")),
            row.get("memory_variant") if q == "Q2" else "not_applicable")

def load_failed_attempt_keys():
    if not CAMPAIGN_LOG.exists():
        return set()
    with CAMPAIGN_LOG.open("r", newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    latest = {}
    for row in rows:
        try:
            k = key(row)
            if k not in latest or row.get("logged_at_utc", "") >= latest[k].get("logged_at_utc", ""):
                latest[k] = row
        except (KeyError, ValueError):
            continue
    return {k for k, row in latest.items() if row.get("runner_status") != "SUCCESS"}

def append_log(row):
    fields = [
        "logged_at_utc", "engine", "query", "profile", "concurrency",
        "repetition", "memory_variant", "cache_flush_status", "runner_status",
        "return_code", "engine_container_state", "container_oom_killed", "log_file", "detail",
    ]
    new = not CAMPAIGN_LOG.exists()
    with CAMPAIGN_LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if new: w.writeheader()
        w.writerow(row)

def call(args, timeout=90):
    return subprocess.run(args, cwd=ROOT, text=True, capture_output=True,
                          timeout=timeout, check=False)

def apply_profile(profile, engine):
    proc = call([
        "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
        str(ROOT / "scripts" / "aplicar_perfil.ps1"),
        "-Perfil", profile, "-Motor", engine,
    ], timeout=180)
    if proc.returncode:
        raise RuntimeError((proc.stderr or proc.stdout)[-2000:])
    name = f"benchmark-json-databases-{engine}-1"
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        inspect = call(["docker", "inspect", "--format", "{{.State.Health.Status}}", name], timeout=20)
        if inspect.returncode == 0 and inspect.stdout.strip() == "healthy":
            return
        time.sleep(2)
    raise RuntimeError(f"{name} no alcanzó healthy en 180 segundos.")

def capture_environment(profiles, cases):
    def read(cmd):
        result = call(cmd, timeout=30)
        return result.stdout.strip() if result.returncode == 0 else None
    info = {
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "host_os": platform.platform(),
        "python_version": sys.version.split()[0],
        "docker_client_version": read(["docker", "version", "--format", "{{.Client.Version}}"]),
        "docker_server_version": read(["docker", "info", "--format", "{{.ServerVersion}}"]),
        "docker_cpus": read(["docker", "info", "--format", "{{.NCPU}}"]),
        "docker_memory_bytes": read(["docker", "info", "--format", "{{.MemTotal}}"]),
        "cgroup_version": read(["docker", "info", "--format", "{{.CgroupVersion}}"]),
        "docker_compose_version": read(["docker", "compose", "version", "--short"]),
        "cadvisor_image": "ghcr.io/google/cadvisor:v0.61.1",
        "node_exporter_image": "prom/node-exporter:v1.9.1",
        "prometheus_scrape_interval_seconds": 1,
        "profiles": {},
    }
    try:
        info["docker_memory_gib"] = round(int(info["docker_memory_bytes"]) / 1024**3, 3)
    except (ValueError, TypeError):
        info["docker_memory_gib"] = None
    for profile in profiles:
        path = ROOT / "config" / "profiles" / f"profile-{profile.lower()}.json"
        info["profiles"][profile] = json.loads(path.read_text(encoding="utf-8-sig"))
    evidence = ROOT / "evidence" / "environment" / "campana_refinada.json"
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    plan = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "expected_runs": len(cases),
        "q1_runs": sum(1 for c in cases if c[2] == "Q1"),
        "q2_runs": sum(1 for c in cases if c[2] == "Q2"),
        "q2_variants": ["constrained", "expanded"],
        "warmup_seconds": 60, "measurement_seconds": 300, "cooldown_seconds": 60,
        "cache_flush": "sync; echo 3 > /proc/sys/vm/drop_caches",
        "profiles": profiles,
    }
    (RESULTS / "campaign_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")

def main():
    parser = argparse.ArgumentParser(description="Campaña oficial refinada: Q1 + Q2 (2 variantes).")
    parser.add_argument("--profiles", nargs="+", choices=["A", "B", "C"], default=["A", "B", "C"])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-resume", action="store_true")
    parser.add_argument("--skip-failed", action="store_true", help="omitir claves cuyo último intento registrado falló")
    args = parser.parse_args()
    cases = []
    for profile in args.profiles:
        for engine in ("mongodb", "postgresql"):
            for query in ("Q1", "Q2"):
                variants = ("constrained", "expanded") if query == "Q2" else ("constrained",)
                for variant in variants:
                    for concurrency in (1, 10, 50):
                        for repetition in (1, 2, 3):
                            cases.append((profile, engine, query, variant, concurrency, repetition))
    print(f"Casos de la matriz solicitada: {len(cases)}", flush=True)
    if args.dry_run:
        return 0
    RESULTS.mkdir(parents=True, exist_ok=True); LOGS.mkdir(parents=True, exist_ok=True)
    capture_environment(args.profiles, cases)
    successes = {key(r) for r in load_summary() if r.get("execution_mode") == "OFFICIAL" and r.get("status") == "SUCCESS"}
    prior_failures = load_failed_attempt_keys() if args.skip_failed else set()
    total = len(cases); attempted = 0; skipped = 0; skipped_failed = 0; failed = 0
    current_pair = None
    for index, (profile, engine, query, variant, concurrency, repetition) in enumerate(cases, 1):
        case_key = (engine, query, profile, str(concurrency), str(repetition),
                    variant if query == "Q2" else "not_applicable")
        if not args.no_resume and case_key in successes:
            skipped += 1
            print(f"[{index}/{total}] existente y válido; se omite: {engine} {query} {profile} c{concurrency} r{repetition} {variant}", flush=True)
            continue
        if args.skip_failed and case_key in prior_failures:
            skipped_failed += 1
            print(f"[{index}/{total}] fallo previo registrado; se conserva y omite: {engine} {query} {profile} c{concurrency} r{repetition} {variant}", flush=True)
            continue
        try:
            if current_pair != (profile, engine):
                apply_profile(profile, engine)
                current_pair = (profile, engine)
            flush = call(CACHE_COMMAND, timeout=180)
            flush_status = "SUCCESS" if flush.returncode == 0 else "ERROR"
            if flush.returncode:
                raise RuntimeError("cache flush falló: " + (flush.stderr or flush.stdout)[-1200:])
            label = f"{engine}_{query}_{profile}_c{concurrency}_r{repetition}_{variant}"
            log_path = LOGS / (label + ".log")
            command = [
                sys.executable, str(RUNNER), "--engine", engine, "--query", query,
                "--profile", profile, "--concurrency", str(concurrency),
                "--repetition", str(repetition), "--memory-variant", variant,
                "--confirm-official",
            ]
            started = datetime.now(timezone.utc).isoformat()
            try:
                proc = call(command, timeout=3600)
                output = proc.stdout + ("\n--- STDERR ---\n" + proc.stderr if proc.stderr else "")
                rc = proc.returncode
            except subprocess.TimeoutExpired as error:
                output = str(error); rc = 124
            name = f"benchmark-json-databases-{engine}-1"
            state_result = call(["docker", "inspect", "--format", "{{.State.Status}}|{{.State.OOMKilled}}", name], timeout=20)
            state_parts = state_result.stdout.strip().split("|", 1) if state_result.returncode == 0 else ["unknown", "unknown"]
            if rc != 0:
                engine_log = call(["docker", "logs", "--tail", "100", name], timeout=20)
                output += "\n--- CONTAINER STATE ---\n" + "|".join(state_parts)
                output += "\n--- CONTAINER LOG ---\n" + (engine_log.stdout + engine_log.stderr)[-10000:]
            log_path.write_text(output, encoding="utf-8", errors="replace")
            matching = [r for r in load_summary() if key(r) == case_key]
            current = max(matching, key=lambda r: r.get("start_utc", "")) if matching else {}
            runner_status = current.get("status", "FAILED")
            if rc != 0 or runner_status != "SUCCESS":
                failed += 1
                detail = output[-1200:].replace("\r", " ").replace("\n", " ")
            else:
                detail = ""
                successes.add(case_key)
            attempted += 1
            append_log({
                "logged_at_utc": started, "engine": engine, "query": query, "profile": profile,
                "concurrency": concurrency, "repetition": repetition,
                "memory_variant": variant if query == "Q2" else "not_applicable",
                "cache_flush_status": flush_status, "runner_status": runner_status,
                "return_code": rc, "engine_container_state": state_parts[0],
                "container_oom_killed": state_parts[1], "log_file": str(log_path.relative_to(ROOT)),
                "detail": detail,
            })
            print(f"[{index}/{total}] {runner_status}: {label}; {attempted} intentos, {failed} pendientes/fallidas", flush=True)
        except Exception as error:
            failed += 1; attempted += 1
            append_log({
                "logged_at_utc": datetime.now(timezone.utc).isoformat(),
                "engine": engine, "query": query, "profile": profile,
                "concurrency": concurrency, "repetition": repetition,
                "memory_variant": variant if query == "Q2" else "not_applicable",
                "cache_flush_status": "ERROR", "runner_status": "FAILED",
                "return_code": 1, "engine_container_state": "unknown",
                "container_oom_killed": "unknown", "log_file": "",
                "detail": f"{type(error).__name__}: {error}",
            })
            print(f"[{index}/{total}] FAILED: {engine} {query} {profile} c{concurrency} r{repetition} {variant}: {error}", flush=True)
            current_pair = None
    requested_keys = {
        (engine, query, profile, str(concurrency), str(repetition),
         variant if query == "Q2" else "not_applicable")
        for profile, engine, query, variant, concurrency, repetition in cases
    }
    completed_requested = len(requested_keys & successes)
    full_matrix = len(cases) == EXPECTED_CASES
    summary = {
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "profiles": args.profiles, "expected_cases": len(cases),
        "attempted": attempted, "skipped_valid": skipped, "skipped_prior_failures": skipped_failed, "failed_or_review": failed,
        "successful_cases": completed_requested,
        "status": "success" if failed == 0 and completed_requested == len(requested_keys) else "incomplete",
    }
    if summary["status"] == "success":
        try:
            apply_profile("A", "mongodb")
            if full_matrix:
                report = call([sys.executable, str(ROOT / "scripts" / "generate_final_report.py")], timeout=600)
                print(report.stdout, flush=True)
                if report.returncode:
                    summary["status"] = "report_error"
                    summary["report_error"] = (report.stderr or report.stdout)[-2000:]
        except Exception as error:
            summary["status"] = "cleanup_error"
            summary["cleanup_error"] = f"{type(error).__name__}: {error}"
    (RESULTS / "campaign_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    return 0 if summary["status"] == "success" else 2

if __name__ == "__main__":
    try: sys.exit(main())
    except KeyboardInterrupt: print("Interrumpida; el estado queda registrado para reanudar.", file=sys.stderr); sys.exit(130)
