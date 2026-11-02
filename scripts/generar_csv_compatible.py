from pathlib import Path
import pandas as pd

root = Path(__file__).resolve().parent.parent
source = root / "results" / "raw" / "formal" / "benchmark_results.csv"
output = root / "report" / "benchmark_results_compatible.csv"

df = pd.read_csv(source, encoding="utf-8-sig")

required = [
    "start_utc", "engine", "profile", "query", "concurrency",
    "repetition", "throughput_qps", "p50_ms", "p95_ms",
    "p99_ms", "status"
]

missing = [c for c in required if c not in df.columns]
if missing:
    raise RuntimeError("Faltan columnas de origen: " + str(missing))

timestamp = pd.to_datetime(df["start_utc"], utc=True, errors="raise")

compatible = pd.DataFrame({
    "timestamp_epoch": timestamp.dt.as_unit("s").astype("int64"),
    "engine": df["engine"],
    "profile": df["profile"],
    "query_id": df["query"],
    "concurrency": df["concurrency"],
    "run_number": df["repetition"],
    "throughput_qps": df["throughput_qps"],
    "latency_p50_ms": df["p50_ms"],
    "latency_p95_ms": df["p95_ms"],
    "latency_p99_ms": df["p99_ms"],
    "cpu_throttled_seconds": pd.NA,
    "max_rss_mb": pd.NA,
    "disk_spill": pd.NA,
    "status": df["status"]
})

output.parent.mkdir(parents=True, exist_ok=True)
compatible.to_csv(output, index=False, encoding="utf-8-sig")

print("Archivo generado:", output)
print("Registros:", len(compatible))
print("Columnas:", len(compatible.columns))
print("\nValores no disponibles:")
for column in ["cpu_throttled_seconds", "max_rss_mb", "disk_spill"]:
    print(column, ":", compatible[column].notna().sum(), "valores")

print("\nPrimeros registros:")
print(compatible.head().to_string(index=False))


