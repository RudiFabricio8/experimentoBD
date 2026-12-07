from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import subprocess
import sys
import threading
import time
import uuid
import urllib.parse
import urllib.request

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from pymongo import MongoClient


ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT_DIR / "config" / "benchmark.json"
ENV_FILE = ROOT_DIR / ".env"
PROFILES_DIR = ROOT_DIR / "config" / "profiles"

ENGINES = {"mongodb", "postgresql"}
QUERIES = {"Q1", "Q2"}
CONCURRENCY_LEVELS = {1, 10, 50}

CONTAINER_NAMES = {
    "mongodb": "benchmark-json-databases-mongodb-1",
    "postgresql": "benchmark-json-databases-postgresql-1",
}

QUERY_FILES = {
    "mongodb": {
        "Q1": ROOT_DIR / "queries" / "mongodb" / "q1_aggregation.js",
        "Q2": ROOT_DIR / "queries" / "mongodb" / "q2_filter_sort_limit.js",
    },
    "postgresql": {
        "Q1": ROOT_DIR / "queries" / "postgresql" / "q1_aggregation.sql",
        "Q2": ROOT_DIR / "queries" / "postgresql" / "q2_filter_sort_limit.sql",
    },
}

EXPECTED_RESULT_COUNTS = {"Q1": 32, "Q2": 1000}
BARRIER_TIMEOUT_SECONDS = 300


# ------------------------------------------------------------
# CONFIGURACIÓN Y CREDENCIALES
# ------------------------------------------------------------

def load_json(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"No se encontró: {path}")
    with path.open("r", encoding="utf-8-sig") as file:
        return json.load(file)


def load_env() -> dict:
    if not ENV_FILE.is_file():
        raise FileNotFoundError("No se encontró el archivo .env")

    values = {}
    with ENV_FILE.open("r", encoding="utf-8-sig") as file:
        for line in file:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")

    required = {
        "MONGO_USER", "MONGO_PASSWORD", "POSTGRES_USER",
        "POSTGRES_PASSWORD", "POSTGRES_DB",
    }
    missing = required - values.keys()
    if missing:
        raise ValueError(f"Faltan variables en .env: {sorted(missing)}")
    return values


def load_query(engine: str, query_name: str) -> str:
    path = QUERY_FILES[engine][query_name]
    if not path.is_file():
        raise FileNotFoundError(f"No se encontró la consulta: {path}")
    content = path.read_text(encoding="utf-8-sig").strip()
    if not content:
        raise ValueError(f"La consulta {engine}/{query_name} está vacía.")
    return content


# ------------------------------------------------------------
# VALIDACIONES
# ------------------------------------------------------------

def validate_config(config: dict) -> None:
    required = {
        "engines", "profiles", "queries", "concurrency_levels",
        "repetitions", "warmup_seconds", "measurement_seconds",
        "cooldown_seconds", "results_directory",
    }
    missing = required - config.keys()
    if missing:
        raise ValueError(
            f"Faltan propiedades en benchmark.json: {sorted(missing)}"
        )

    if not config["engines"] or not set(config["engines"]).issubset(ENGINES):
        raise ValueError("Motores no válidos.")
    if not config["queries"] or not set(config["queries"]).issubset(QUERIES):
        raise ValueError("Consultas no válidas.")
    if (
        not config["concurrency_levels"]
        or not set(config["concurrency_levels"]).issubset(CONCURRENCY_LEVELS)
    ):
        raise ValueError("Niveles de concurrencia no válidos.")
    if not config["profiles"]:
        raise ValueError("No se definieron perfiles.")

    for key in (
        "repetitions", "warmup_seconds",
        "measurement_seconds", "cooldown_seconds",
    ):
        value = config[key]
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"Valor no válido para {key}.")

    if config["repetitions"] < 1:
        raise ValueError("Debe existir al menos una repetición.")
    if config["measurement_seconds"] < 1:
        raise ValueError("La medición debe durar al menos un segundo.")
    if (
        not isinstance(config["results_directory"], str)
        or not config["results_directory"].strip()
    ):
        raise ValueError("results_directory debe ser una ruta no vacía.")

    for profile in config["profiles"]:
        if profile not in {"A", "B", "C"}:
            raise ValueError(f"Perfil no permitido: {profile}")
        profile_data = load_json(
            PROFILES_DIR / f"profile-{profile.lower()}.json"
        )
        if (
            profile_data.get("cpus", 0) <= 0
            or not profile_data.get("memory")
            or not profile_data.get("memory_swap")
        ):
            raise ValueError(f"Configuración inválida del perfil {profile}.")


def docker_inspect(container: str) -> dict:
    result = subprocess.run(
        ["docker", "inspect", container],
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"No se pudo inspeccionar el contenedor {container}. "
            "Comprueba que Docker Desktop esté activo."
        )
    return json.loads(result.stdout)[0]


def validate_container(engine: str, profile: str) -> None:
    selected = CONTAINER_NAMES[engine]
    other_engine = "postgresql" if engine == "mongodb" else "mongodb"
    other = CONTAINER_NAMES[other_engine]

    selected_info = docker_inspect(selected)
    other_info = docker_inspect(other)

    if not selected_info["State"]["Running"]:
        raise RuntimeError(f"El contenedor de {engine} no está ejecutándose.")
    if selected_info["State"].get("Health", {}).get("Status") != "healthy":
        raise RuntimeError(f"El contenedor de {engine} todavía no está saludable.")
    if other_info["State"]["Running"]:
        raise RuntimeError(
            f"El otro motor ({other_engine}) también está activo. "
            "Deténlo antes de medir."
        )

    profile_data = load_json(
        PROFILES_DIR / f"profile-{profile.lower()}.json"
    )
    host_config = selected_info["HostConfig"]

    expected_cpu = int(float(profile_data["cpus"]) * 1_000_000_000)
    expected_memory = (
        int(profile_data["memory"].lower().replace("m", "")) * 1024 * 1024
    )
    expected_swap = (
        int(profile_data["memory_swap"].lower().replace("m", "")) * 1024 * 1024
    )

    if host_config.get("NanoCpus") != expected_cpu:
        raise RuntimeError("El límite de CPU no coincide con el perfil.")
    if host_config.get("Memory") != expected_memory:
        raise RuntimeError("La RAM no coincide con el perfil.")
    if host_config.get("MemorySwap") != expected_swap:
        raise RuntimeError("El límite de memoria + swap no coincide con el perfil.")
    # Docker Desktop on cgroups v2 does not expose MemorySwappiness in
    # HostConfig. A memory+swap limit equal to the RAM limit means the
    # container receives no additional swap allowance; validate that invariant.
    cgroup_version = subprocess.run(
        ["docker", "info", "--format", "{{.CgroupVersion}}"],
        capture_output=True, text=True, check=False,
    ).stdout.strip()
    if cgroup_version == "2":
        if expected_swap != expected_memory:
            raise RuntimeError(
                "En cgroups v2 el protocolo requiere memory_swap igual a memory "
                "para no permitir swap adicional."
            )
        memory_policy = "cgroups_v2_no_additional_swap"
    else:
        if host_config.get("MemorySwappiness") != 0:
            raise RuntimeError("memory_swappiness debe ser 0 según el protocolo.")
        memory_policy = "swappiness_0"

    print(
        f"Contenedor validado: {engine}, perfil {profile}, "
        f"{profile_data['cpus']} CPU, {profile_data['memory']} RAM; "
        f"política de memoria {memory_policy}."
    )


# ------------------------------------------------------------
# CONSULTAS
# ------------------------------------------------------------

def execute_mongodb(collection, query_name: str, memory_variant: str):
    if query_name == "Q1":
        pipeline = [
            {"$unwind": "$items"},
            {"$match": {"items.price": {"$gt": 50}}},
            {
                "$group": {
                    "_id": {
                        "country": "$customer.geo.country",
                        "category": "$items.category",
                    },
                    "total_amount": {
                        "$sum": {
                            "$multiply": ["$items.qty", "$items.price"]
                        }
                    },
                    "average_revenue": {"$avg": {"$multiply": ["$items.qty", "$items.price"]}},
                    "item_count": {"$sum": 1},
                }
            },
            {
                "$project": {
                    "_id": 0,
                    "country": "$_id.country",
                    "category": "$_id.category",
                    "total_amount": {"$round": ["$total_amount", 2]},
                    "average_revenue": {"$round": ["$average_revenue", 2]},
                    "item_count": 1,
                }
            },
            {"$sort": {"country": 1, "category": 1}},
        ]
        return list(collection.aggregate(pipeline, allowDiskUse=False))

    if query_name == "Q2":
        cursor = (
            collection.find(
                {
                    "payment.status": "completed",
                    "timestamp": {"$gte": "2026-01-01T00:00:00Z"},
                },
                {
                    "_id": 0,
                    "order_id": 1,
                    "customer.id": 1,
                    "payment.final_total": 1,
                },
            )
            .sort([("payment.final_total", -1), ("order_id", 1)])
            .limit(1000)
        )
        cursor.allow_disk_use(memory_variant == "expanded")
        return list(cursor)

    raise ValueError(f"Consulta MongoDB no reconocida: {query_name}")


def execute_postgresql(connection, query: str, query_name: str, memory_variant: str):
    with connection.cursor() as cursor:
        if query_name == "Q2":
            work_mem = "64MB" if memory_variant == "expanded" else "4MB"
            cursor.execute("SELECT set_config('work_mem', %s, false)", (work_mem,))
        cursor.execute(query)
        return cursor.fetchall()


# ------------------------------------------------------------
# CONEXIONES Y EJECUCIÓN
# ------------------------------------------------------------

def create_connection(engine: str, env: dict):
    if engine == "mongodb":
        client = MongoClient(
            host="127.0.0.1",
            port=27017,
            username=env["MONGO_USER"],
            password=env["MONGO_PASSWORD"],
            authSource="admin",
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=5000,
            appname="json_database_benchmark",
        )
        client.admin.command("ping")
        return client

    return psycopg.connect(
        host="127.0.0.1",
        port=5433,
        dbname=env["POSTGRES_DB"],
        user=env["POSTGRES_USER"],
        password=env["POSTGRES_PASSWORD"],
        connect_timeout=5,
        application_name="json_database_benchmark",
        autocommit=True,
    )


def close_connection(connection) -> None:
    if connection is not None:
        try:
            connection.close()
        except Exception:
            pass


def execute_once(
    engine: str,
    query_name: str,
    connection,
    sql_query: str | None,
    memory_variant: str,
):
    if engine == "mongodb":
        return execute_mongodb(
            connection["benchmark"]["orders"],
            query_name,
            memory_variant,
        )
    return execute_postgresql(connection, sql_query, query_name, memory_variant)


# ------------------------------------------------------------
# TRABAJADORES CON SINCRONIZACIÓN SEGURA
# ------------------------------------------------------------

def worker(
    worker_id: int,
    engine: str,
    query_name: str,
    env: dict,
    sql_query: str | None,
    warmup_seconds: int,
    measurement_seconds: int,
    barrier: threading.Barrier,
    memory_variant: str,
):
    connection = None
    latencies = []
    errors = 0
    first_result_count = None
    inconsistent_counts = 0
    measurement_started = None

    try:
        connection = create_connection(engine, env)
        barrier.wait(timeout=BARRIER_TIMEOUT_SECONDS)

        warmup_deadline = time.monotonic() + warmup_seconds
        while time.monotonic() < warmup_deadline:
            # Los errores durante warm-up invalidan la ejecución.
            execute_once(engine, query_name, connection, sql_query, memory_variant)

        barrier.wait(timeout=BARRIER_TIMEOUT_SECONDS)

        measurement_started = time.monotonic()
        measurement_started_utc = datetime.now(timezone.utc).isoformat()
        measurement_deadline = measurement_started + measurement_seconds

        while time.monotonic() < measurement_deadline:
            operation_started = time.perf_counter()
            try:
                result = execute_once(
                    engine, query_name, connection, sql_query, memory_variant
                )
                elapsed_ms = (time.perf_counter() - operation_started) * 1000
                latencies.append(elapsed_ms)

                result_count = len(result)
                if first_result_count is None:
                    first_result_count = result_count
                elif result_count != first_result_count:
                    inconsistent_counts += 1

            except Exception:
                errors += 1
                if engine == "postgresql" and connection.closed:
                    raise
                if engine == "mongodb":
                    raise

        elapsed_seconds = time.monotonic() - measurement_started
        measurement_ended_utc = datetime.now(timezone.utc).isoformat()
        return {
            "worker_id": worker_id,
            "latencies": latencies,
            "errors": errors,
            "result_count": first_result_count,
            "inconsistent_counts": inconsistent_counts,
            "measurement_elapsed_seconds": elapsed_seconds,
            "measurement_started_utc": measurement_started_utc,
            "measurement_ended_utc": measurement_ended_utc,
        }

    except BaseException:
        # Rompe ambas fases de sincronización si cualquier trabajador falla.
        try:
            barrier.abort()
        except Exception:
            pass
        raise

    finally:
        close_connection(connection)


# ------------------------------------------------------------
# ESTADÍSTICAS
# ------------------------------------------------------------

def percentile(values: list[float], percent: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]

    position = (len(ordered) - 1) * percent / 100
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]

    return (
        ordered[lower] * (upper - position)
        + ordered[upper] * (position - lower)
    )


def calculate_statistics(latencies: list[float]) -> dict:
    if not latencies:
        return {
            "p50_ms": None, "p95_ms": None, "p99_ms": None,
            "mean_ms": None, "min_ms": None, "max_ms": None,
        }
    return {
        "p50_ms": percentile(latencies, 50),
        "p95_ms": percentile(latencies, 95),
        "p99_ms": percentile(latencies, 99),
        "mean_ms": statistics.fmean(latencies),
        "min_ms": min(latencies),
        "max_ms": max(latencies),
    }


# ------------------------------------------------------------
# CSV
# ------------------------------------------------------------

def append_summary(path: Path, row: dict) -> None:
    fields = list(row.keys())
    write_header = not path.exists() or path.stat().st_size == 0

    if not write_header:
        with path.open("r", newline="", encoding="utf-8-sig") as existing:
            existing_header = next(csv.reader(existing), [])
        if existing_header != fields:
            raise RuntimeError(
                "benchmark_results.csv tiene columnas de una versión anterior. "
                "Renómbralo como respaldo antes de usar este ejecutor; "
                "no se sobrescribirá."
            )

    with path.open("a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        if write_header:
            writer.writeheader()
        writer.writerow(row)


def save_latencies(path: Path, latencies: list[dict]) -> None:
    fields = ["worker_id", "operation", "latency_ms"]
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(latencies)



# ------------------------------------------------------------
# MÉTRICAS PROMETHEUS (captura posterior de ventana medida)
# ------------------------------------------------------------

def prometheus_query_range(prom_url: str, promql: str, start_utc: datetime, end_utc: datetime, step: str = "5s") -> list[dict]:
    params = urllib.parse.urlencode({
        "query": promql,
        "start": start_utc.timestamp(),
        "end": end_utc.timestamp(),
        "step": step,
    })
    url = f"{prom_url.rstrip('/')}/api/v1/query_range?{params}"
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if payload.get("status") != "success":
        raise RuntimeError(f"Prometheus query falló: {payload}")
    return payload.get("data", {}).get("result", [])

def container_docker_id(container_name: str) -> str:
    info = docker_inspect(container_name)
    return info["Id"]

def collect_prometheus_metrics(engine: str, start_utc: datetime, end_utc: datetime, prom_url: str = "http://localhost:9090") -> dict:
    container_id = container_docker_id(CONTAINER_NAMES[engine])
    selector = f'id="/docker/{container_id}"'
    queries = {
        "cpu_cores": f'rate(container_cpu_usage_seconds_total{{{selector}}}[1m])',
        "memory_working_set_mib": f'container_memory_working_set_bytes{{{selector}}} / 1024 / 1024',
        "memory_rss_mib": f'container_memory_rss{{{selector}}} / 1024 / 1024',
        "cpu_throttled_seconds_per_second": f'rate(container_cpu_cfs_throttled_seconds_total{{{selector}}}[1m])',
        "cpu_throttled_periods_percent": f'100 * rate(container_cpu_cfs_throttled_periods_total{{{selector}}}[1m]) / rate(container_cpu_cfs_periods_total{{{selector}}}[1m])',
        "oom_events_total": f'container_oom_events_total{{{selector}}}',
        "container_fs_read_bytes_per_second": f'sum(rate(container_fs_reads_bytes_total{{{selector}}}[1m]))',
        "container_fs_write_bytes_per_second": f'sum(rate(container_fs_writes_bytes_total{{{selector}}}[1m]))',
        "host_disk_read_bytes_per_second": 'sum(rate(node_disk_read_bytes_total[1m]))',
        "host_disk_write_bytes_per_second": 'sum(rate(node_disk_written_bytes_total[1m]))',
        "host_swap_free_bytes": 'node_memory_SwapFree_bytes',
        "host_swap_total_bytes": 'node_memory_SwapTotal_bytes',
    }
    collected = {}
    raw_rows = []
    for metric, promql in queries.items():
        series = prometheus_query_range(prom_url, promql, start_utc, end_utc)
        values = []
        for item in series:
            for ts, val in item.get("values", []):
                try:
                    numeric = float(val)
                    if math.isfinite(numeric):
                        values.append(numeric)
                        raw_rows.append({"metric": metric, "timestamp_utc": datetime.fromtimestamp(float(ts), timezone.utc).isoformat(), "value": numeric})
                except (TypeError, ValueError):
                    continue
        collected[f"{metric}_samples"] = len(values)
        collected[f"{metric}_mean"] = round(statistics.mean(values), 6) if values else None
        collected[f"{metric}_max"] = round(max(values), 6) if values else None
        collected[f"{metric}_min"] = round(min(values), 6) if values else None
        if metric == "oom_events_total" and values:
            collected["oom_events_delta"] = round(max(values) - min(values), 6)
    measured_seconds = max(0.0, (end_utc - start_utc).total_seconds())
    throttled_rate = collected.get("cpu_throttled_seconds_per_second_mean")
    collected["cpu_throttled_seconds_estimate"] = (
        round(throttled_rate * measured_seconds, 6)
        if throttled_rate is not None else None
    )
    swap_total = collected.get("host_swap_total_bytes_mean")
    swap_free = collected.get("host_swap_free_bytes_mean")
    collected["host_swap_used_mib_mean"] = (
        round((swap_total - swap_free) / 1024 / 1024, 3)
        if swap_total is not None and swap_free is not None else None
    )
    collected["prometheus_status"] = "SUCCESS" if any(collected.get(k, 0) for k in ("cpu_cores_samples", "memory_working_set_mib_samples")) else "NO_DATA"
    return collected, raw_rows


def plan_document_counts(engine: str, query_name: str, plan: dict):
    if engine == "mongodb":
        def find_examined(value):
            if isinstance(value, dict):
                if isinstance(value.get("totalDocsExamined"), (int, float)):
                    return int(value["totalDocsExamined"])
                for child in value.values():
                    result = find_examined(child)
                    if result is not None:
                        return result
            elif isinstance(value, list):
                for child in value:
                    result = find_examined(child)
                    if result is not None:
                        return result
            return None
        documents = find_examined(plan)
    else:
        documents = 0
        def scan(value):
            nonlocal documents
            if isinstance(value, dict):
                if value.get("Relation Name") == "orders":
                    rows = float(value.get("Actual Rows") or 0)
                    removed = float(value.get("Rows Removed by Filter") or 0)
                    loops = float(value.get("Actual Loops") or 0)
                    documents += int((rows + removed) * loops)
                for child in value.values():
                    scan(child)
            elif isinstance(value, list):
                for child in value:
                    scan(child)
        scan(plan)
    if documents:
        documents = min(int(documents), 500_000)
    else:
        documents = None
    items = documents * 3 if query_name == "Q1" and documents else (0 if query_name == "Q2" else None)
    return documents, items


def collect_execution_plan(engine: str, query_name: str, query: str | None, env: dict, memory_variant: str):
    if engine == "mongodb":
        client = create_connection(engine, env)
        try:
            database = client["benchmark"]
            if query_name == "Q1":
                pipeline = [
                    {"$unwind": "$items"},
                    {"$match": {"items.price": {"$gt": 50}}},
                    {"$group": {"_id": {"country": "$customer.geo.country", "category": "$items.category"},
                                "total_amount": {"$sum": {"$multiply": ["$items.qty", "$items.price"]}},
                                "average_revenue": {"$avg": {"$multiply": ["$items.qty", "$items.price"]}},
                                "item_count": {"$sum": 1}}},
                    {"$project": {"_id": 0, "country": "$_id.country", "category": "$_id.category",
                                  "total_amount": {"$round": ["$total_amount", 2]},
                                  "average_revenue": {"$round": ["$average_revenue", 2]}, "item_count": 1}},
                    {"$sort": {"country": 1, "category": 1}},
                ]
                command = {"aggregate": "orders", "pipeline": pipeline, "cursor": {}, "allowDiskUse": False}
            else:
                command = {"find": "orders",
                           "filter": {"payment.status": "completed", "timestamp": {"$gte": "2026-01-01T00:00:00Z"}},
                           "projection": {"_id": 0, "order_id": 1, "customer.id": 1, "payment.final_total": 1},
                           "sort": {"payment.final_total": -1, "order_id": 1}, "limit": 1000,
                           "allowDiskUse": memory_variant == "expanded"}
            plan = database.command({"explain": command, "verbosity": "executionStats"})
        finally:
            client.close()
    else:
        connection = create_connection(engine, env)
        try:
            with connection.cursor() as cursor:
                if query_name == "Q2":
                    cursor.execute("SELECT set_config('work_mem', %s, false)", ("64MB" if memory_variant == "expanded" else "4MB",))
                cursor.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query.rstrip().rstrip(";"))
                plan = cursor.fetchone()[0]
        finally:
            connection.close()

    def spilled(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key == "usedDisk" and child is True:
                    return True
                if key == "Sort Method" and isinstance(child, str) and ("disk" in child.lower() or "external" in child.lower()):
                    return True
                if key in {"Temp Read Blocks", "Temp Written Blocks"} and isinstance(child, (int, float)) and child > 0:
                    return True
                if spilled(child):
                    return True
        elif isinstance(value, list):
            return any(spilled(child) for child in value)
        return False
    return plan, spilled(plan), *plan_document_counts(engine, query_name, plan)

# ------------------------------------------------------------
# EJECUCIÓN DE UNA PRUEBA
# ------------------------------------------------------------

def run_benchmark(
    engine: str,
    query_name: str,
    profile: str,
    concurrency: int,
    repetition: int,
    config: dict,
    env: dict,
    results_dir: Path,
    smoke: bool,
    memory_variant: str,
):
    if engine not in config["engines"]:
        raise ValueError("El motor no está incluido en benchmark.json.")
    if query_name not in config["queries"]:
        raise ValueError("La consulta no está incluida en benchmark.json.")
    if profile not in config["profiles"]:
        raise ValueError("El perfil no está incluido en benchmark.json.")
    if concurrency not in config["concurrency_levels"]:
        raise ValueError("La concurrencia no está incluida en benchmark.json.")
    if repetition < 1 or repetition > config["repetitions"]:
        raise ValueError("Número de repetición fuera de rango.")

    validate_container(engine, profile)

    # Los archivos se verifican. PostgreSQL ejecuta el SQL cargado;
    # MongoDB ejecuta las pipelines PyMongo definidas en este archivo.
    query_content = load_query(engine, query_name)
    sql_query = query_content if engine == "postgresql" else None

    warmup = 2 if smoke else config["warmup_seconds"]
    duration = 10 if smoke else config["measurement_seconds"]
    cooldown = 2 if smoke else config["cooldown_seconds"]

    print("\nPreparando ejecución...")
    print(f"Modo: {'SMOKE (no oficial)' if smoke else 'OFICIAL'}")
    print(f"Motor: {engine}")
    print(f"Consulta: {query_name}")
    print(f"Perfil: {profile}")
    print(f"Concurrencia: {concurrency}")
    print(f"Repetición: {repetition}")
    print(f"Calentamiento: {warmup}s")
    print(f"Medición: {duration}s")
    print(f"Enfriamiento: {cooldown}s")

    barrier = threading.Barrier(concurrency)
    all_results = []
    failure = None

    print("\nConectando trabajadores...")
    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        futures = [
            executor.submit(
                worker,
                worker_id,
                engine,
                query_name,
                env,
                sql_query,
                warmup,
                duration,
                barrier,
                memory_variant,
            )
            for worker_id in range(1, concurrency + 1)
        ]

        try:
            for future in as_completed(futures):
                all_results.append(future.result())
        except Exception as error:
            failure = error
            try:
                barrier.abort()
            except Exception:
                pass
            for future in futures:
                future.cancel()

    if failure is not None:
        print(f"DETALLE DEL FALLO: {type(failure).__name__}: {failure!r}")
        raise RuntimeError(
            "La ejecución falló durante conexión, calentamiento "
            "o medición. No se generará un resultado válido."
        ) from failure

    start_time_dt = min(
        datetime.fromisoformat(item["measurement_started_utc"]) for item in all_results
    )
    end_time_dt = max(
        datetime.fromisoformat(item["measurement_ended_utc"]) for item in all_results
    )
    start_time = start_time_dt.isoformat()
    end_time = end_time_dt.isoformat()

    print("\nConsultando métricas Prometheus de la ventana medida...")
    try:
        prom_metrics, prom_raw_rows = collect_prometheus_metrics(
            engine, start_time_dt, end_time_dt
        )
    except Exception as prom_error:
        prom_metrics = {"prometheus_status": "ERROR", "prometheus_error": str(prom_error)[:500]}
        prom_raw_rows = []
        print(f"ADVERTENCIA: no se pudieron obtener métricas Prometheus: {prom_error}")

    latencies = []
    errors = 0
    inconsistent_counts = 0
    result_counts = []
    worker_elapsed = []

    for result in all_results:
        errors += result["errors"]
        inconsistent_counts += result["inconsistent_counts"]
        worker_elapsed.append(result["measurement_elapsed_seconds"])

        if result["result_count"] is not None:
            result_counts.append(result["result_count"])

        for operation, latency in enumerate(result["latencies"], start=1):
            latencies.append({
                "worker_id": result["worker_id"],
                "operation": operation,
                "latency_ms": round(latency, 6),
            })

    completed = len(latencies)
    if result_counts and len(set(result_counts)) > 1:
        inconsistent_counts += 1

    result_count = result_counts[0] if result_counts else None
    expected_count = EXPECTED_RESULT_COUNTS[query_name]

    # La duración observada corresponde al trabajador que tardó más.
    # Las operaciones completadas se agregan entre todos los trabajadores.
    actual_duration = max(worker_elapsed) if worker_elapsed else 0.0
    qps = completed / actual_duration if actual_duration > 0 else 0.0

    if result_count != expected_count:
        print(
            "ADVERTENCIA: la cantidad de resultados no coincide "
            f"con la esperada ({expected_count})."
        )
    if inconsistent_counts:
        print("ADVERTENCIA: hubo variaciones en la cantidad de resultados.")
    if errors:
        print(f"ADVERTENCIA: se registraron {errors} errores de consulta.")

    stats = calculate_statistics(
        [item["latency_ms"] for item in latencies]
    )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    identifier = (
        f"{'smoke' if smoke else 'official'}_{engine}_{query_name}_{profile}_"
        f"c{concurrency}_r{repetition}_{memory_variant}_{timestamp}_{uuid.uuid4().hex[:6]}"
    )

    plan_dir = results_dir / "plans"
    plan_dir.mkdir(parents=True, exist_ok=True)
    plan_file = plan_dir / f"plan_{identifier}.json"
    plan_status = "SUCCESS"
    disk_spill = None
    documents_examined = None
    items_examined = None
    try:
        plan, disk_spill, documents_examined, items_examined = collect_execution_plan(
            engine, query_name, sql_query, env, memory_variant
        )
        plan_file.write_text(json.dumps(plan, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    except Exception as plan_error:
        plan_status = "ERROR"
        plan_file.write_text(json.dumps({"error": f"{type(plan_error).__name__}: {plan_error}"}, indent=2), encoding="utf-8")

    latency_file = results_dir / f"latencies_{identifier}.csv"
    summary_file = results_dir / "benchmark_results.csv"

    metrics_file = results_dir / f"metrics_{identifier}.csv"
    with metrics_file.open("w", newline="", encoding="utf-8") as metrics_handle:
        metrics_fields = ["metric", "timestamp_utc", "value"]
        metrics_writer = csv.DictWriter(metrics_handle, fieldnames=metrics_fields)
        metrics_writer.writeheader()
        metrics_writer.writerows(prom_raw_rows)

    summary = {
        "execution_id": identifier,
        "execution_mode": "SMOKE" if smoke else "OFFICIAL",
        "engine": engine,
        "query": query_name,
        "memory_variant": memory_variant if query_name == "Q2" else "not_applicable",
        "memory_setting": (
            ("allowDiskUse=" + ("true" if memory_variant == "expanded" else "false"))
            if engine == "mongodb" and query_name == "Q2"
            else ("work_mem=" + ("64MB" if memory_variant == "expanded" else "4MB"))
            if engine == "postgresql" and query_name == "Q2"
            else "not_applicable"
        ),
        "profile": profile,
        "concurrency": concurrency,
        "repetition": repetition,
        "start_utc": start_time,
        "end_utc": end_time,
        "warmup_seconds": warmup,
        "measurement_seconds_configured": duration,
        "measurement_seconds_observed": round(actual_duration, 6),
        "cooldown_seconds": cooldown,
        "completed_operations": completed,
        "errors": errors,
        "inconsistent_result_counts": inconsistent_counts,
        "results_per_operation": result_count,
        "expected_results_per_operation": expected_count,
        "throughput_qps": round(qps, 6),
        "p50_ms": stats["p50_ms"],
        "p95_ms": stats["p95_ms"],
        "p99_ms": stats["p99_ms"],
        "mean_ms": stats["mean_ms"],
        "min_ms": stats["min_ms"],
        "max_ms": stats["max_ms"],
        "latencies_file": latency_file.name,
        "metrics_file": metrics_file.name,
        "plan_file": str(plan_file.relative_to(results_dir)),
        "plan_status": plan_status,
        "disk_spill": disk_spill,
        "documents_examined": documents_examined,
        "items_examined": items_examined,
        "cpu_core_seconds": (
            round(prom_metrics["cpu_cores_mean"] * actual_duration, 6)
            if prom_metrics.get("cpu_cores_mean") is not None else None
        ),
        "cpu_core_seconds_per_1000_documents": (
            round(prom_metrics["cpu_cores_mean"] * actual_duration * 1000 / documents_examined, 8)
            if prom_metrics.get("cpu_cores_mean") is not None and documents_examined else None
        ),
        "max_rss_mib_per_1000_documents": (
            round(prom_metrics["memory_rss_mib_max"] * 1000 / documents_examined, 6)
            if prom_metrics.get("memory_rss_mib_max") is not None and documents_examined else None
        ),
        **prom_metrics,
        "status": (
            "SUCCESS"
            if completed > 0
            and errors == 0
            and inconsistent_counts == 0
            and result_count == expected_count
            and (smoke or prom_metrics.get("prometheus_status") == "SUCCESS")
            and plan_status == "SUCCESS"
            else "REVIEW"
        ),
    }

    save_latencies(latency_file, latencies)
    append_summary(summary_file, summary)

    print("\n" + "=" * 55)
    print("RESULTADO DE LA EJECUCIÓN")
    print("=" * 55)
    print(f"Modo: {summary['execution_mode']}")
    print(f"Operaciones completadas: {completed}")
    print(f"Errores: {errors}")
    print(f"Resultados por operación: {result_count}")
    print(f"Duración observada: {actual_duration:.4f}s")
    print(f"QPS: {qps:.4f}")
    print(f"p50: {stats['p50_ms']}")
    print(f"p95: {stats['p95_ms']}")
    print(f"p99: {stats['p99_ms']}")
    print(f"Estado: {summary['status']}")
    print(f"Estado métricas Prometheus: {summary.get('prometheus_status', 'N/A')}")
    print(f"CSV métricas: {metrics_file}")
    print(f"CSV resumen: {summary_file}")
    print(f"CSV latencias: {latency_file}")

    if cooldown:
        print(f"\nEnfriamiento: {cooldown} segundos.")
        time.sleep(cooldown)

    return summary


# ------------------------------------------------------------
# ARGUMENTOS Y PROGRAMA PRINCIPAL
# ------------------------------------------------------------

def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Ejecutor del benchmark MongoDB vs PostgreSQL JSONB."
    )
    parser.add_argument("--engine", choices=sorted(ENGINES), required=True)
    parser.add_argument("--query", choices=sorted(QUERIES), required=True)
    parser.add_argument("--profile", choices=["A", "B", "C"], required=True)
    parser.add_argument(
        "--concurrency",
        type=int,
        choices=sorted(CONCURRENCY_LEVELS),
        required=True,
    )
    parser.add_argument("--repetition", type=int, default=1)
    parser.add_argument(
        "--memory-variant", choices=["constrained", "expanded"],
        default="constrained", help="Q2: allowDiskUse/work_mem bajo o alto."
    )

    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--smoke",
        action="store_true",
        help="Prueba corta de validación; no es una medición oficial.",
    )
    mode.add_argument(
        "--confirm-official",
        action="store_true",
        help="Autoriza los tiempos completos de la matriz experimental.",
    )
    return parser.parse_args()


def main():
    args = parse_arguments()
    try:
        config = load_json(CONFIG_FILE)
        validate_config(config)
        env = load_env()

        base_results_dir = ROOT_DIR / config["results_directory"]
        results_dir = base_results_dir / ("smoke_final" if args.smoke else "formal_refined")
        results_dir.mkdir(parents=True, exist_ok=True)

        run_benchmark(
            engine=args.engine,
            query_name=args.query,
            profile=args.profile,
            concurrency=args.concurrency,
            repetition=args.repetition,
            config=config,
            env=env,
            results_dir=results_dir,
            smoke=args.smoke,
            memory_variant=args.memory_variant,
        )
        return 0

    except Exception as error:
        print(f"\nERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
