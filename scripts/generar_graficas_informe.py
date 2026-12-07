from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "raw" / "formal_refined"
OUTPUT = ROOT / "report" / "figures"

CSV_FILE = RESULTS / "benchmark_results.csv"
OUTPUT.mkdir(parents=True, exist_ok=True)

# Cargar exclusivamente ejecuciones oficiales válidas.
df = pd.read_csv(CSV_FILE, encoding="utf-8-sig")
df = df[
    (df["execution_mode"] == "OFFICIAL") &
    (df["status"] == "SUCCESS")
].copy()

for col in ["concurrency", "throughput_qps", "p99_ms"]:
    df[col] = pd.to_numeric(df[col], errors="coerce")

if df.empty:
    raise RuntimeError("No se encontraron ejecuciones oficiales válidas.")

# Promedios de throughput y P99 por condición.
summary = (
    df.groupby(["engine", "query", "concurrency"], as_index=False)
      .agg(
          throughput_qps=("throughput_qps", "mean"),
          p99_ms=("p99_ms", "mean"),
          repetitions=("execution_id", "count")
      )
)

# Leer métricas Prometheus asociadas a cada ejecución.
resource_rows = []

for _, row in df.iterrows():
    metric_path = RESULTS / str(row["metrics_file"])

    if not metric_path.exists():
        raise FileNotFoundError("No existe el archivo: " + str(metric_path))

    metrics = pd.read_csv(metric_path, encoding="utf-8-sig")

    required = {"metric", "value"}
    if not required.issubset(metrics.columns):
        raise RuntimeError("Formato inesperado en " + str(metric_path))

    metrics["value"] = pd.to_numeric(metrics["value"], errors="coerce")

    record = {
        "engine": row["engine"],
        "query": row["query"],
        "concurrency": int(row["concurrency"]),
    }

    for metric_name in [
        "cpu_throttled_periods_percent",
        "memory_working_set_mib"
    ]:
        values = metrics.loc[
            metrics["metric"] == metric_name, "value"
        ].dropna()

        if values.empty:
            raise RuntimeError(
                "No hay muestras de " + metric_name +
                " en " + str(metric_path)
            )

        record[metric_name + "_mean"] = values.mean()
        record[metric_name + "_max"] = values.max()

    resource_rows.append(record)

resources = pd.DataFrame(resource_rows)

# Promediar primero por ejecución y después por condición.
resource_summary = (
    resources.groupby(
        ["engine", "query", "concurrency"], as_index=False
    )
    .agg(
        throttling_percent=(
            "cpu_throttled_periods_percent_mean", "mean"
        ),
        working_set_mean_mib=(
            "memory_working_set_mib_mean", "mean"
        ),
        working_set_max_mib=(
            "memory_working_set_mib_max", "mean"
        )
    )
)

# Gráficas P99 separadas por consulta.
for query in ["Q1", "Q2"]:
    fig, ax = plt.subplots(figsize=(9, 5))

    subset = summary[summary["query"] == query]

    for engine in ["mongodb", "postgresql"]:
        series = (
            subset[subset["engine"] == engine]
            .set_index("concurrency")
            .reindex([1, 10, 50])
        )

        ax.plot(
            [1, 10, 50],
            series["p99_ms"],
            marker="o",
            linewidth=2,
            label=engine.capitalize()
        )

    ax.set_title("Latencia P99 frente a concurrencia - " + query)
    ax.set_xlabel("Concurrencia")
    ax.set_ylabel("Latencia P99 (ms)")
    ax.set_xticks([1, 10, 50])
    ax.grid(True, alpha=0.3)
    ax.legend()

    if query == "Q1":
        ax.annotate(
            "PostgreSQL c50: condición no completada",
            xy=(0.5, 0.02),
            xycoords="axes fraction",
            fontsize=9
        )

    fig.tight_layout()
    fig.savefig(OUTPUT / ("p99_" + query.lower() + ".png"), dpi=180)
    plt.close(fig)

# Throttling frente a throughput.
scatter = summary.merge(
    resource_summary,
    on=["engine", "query", "concurrency"],
    how="inner"
)

fig, ax = plt.subplots(figsize=(10, 6))

for engine in ["mongodb", "postgresql"]:
    part = scatter[scatter["engine"] == engine]

    ax.scatter(
        part["throughput_qps"],
        part["throttling_percent"],
        s=65,
        label=engine.capitalize()
    )

    for _, point in part.iterrows():
        ax.annotate(
            point["query"] + "-c" + str(int(point["concurrency"])),
            (point["throughput_qps"], point["throttling_percent"]),
            fontsize=8,
            xytext=(4, 4),
            textcoords="offset points"
        )

ax.set_title("Throttling de CPU frente a throughput")
ax.set_xlabel("Throughput (QPS)")
ax.set_ylabel("Periodos CFS con throttling (%)")
ax.grid(True, alpha=0.3)
ax.legend()
fig.tight_layout()
fig.savefig(OUTPUT / "throttling_vs_throughput.png", dpi=180)
plt.close(fig)

# Working set: media y promedio de máximos por ejecución.
fig, ax = plt.subplots(figsize=(11, 6))

for engine in ["mongodb", "postgresql"]:
    for query in ["Q1", "Q2"]:
        part = resource_summary[
            (resource_summary["engine"] == engine) &
            (resource_summary["query"] == query)
        ].sort_values("concurrency")

        if part.empty:
            continue

        label = engine.capitalize() + " " + query

        ax.plot(
            part["concurrency"],
            part["working_set_mean_mib"],
            marker="o",
            label=label + " - media"
        )

        ax.plot(
            part["concurrency"],
            part["working_set_max_mib"],
            marker="x",
            linestyle="--",
            label=label + " - promedio de máximos"
        )

ax.set_title("Memoria working set frente a concurrencia")
ax.set_xlabel("Concurrencia")
ax.set_ylabel("Memoria (MiB)")
ax.set_xticks([1, 10, 50])
ax.grid(True, alpha=0.3)
ax.legend(fontsize=8)
fig.tight_layout()
fig.savefig(OUTPUT / "working_set_vs_concurrency.png", dpi=180)
plt.close(fig)

# Exportar tablas auxiliares para conservar los datos utilizados.
summary.to_csv(
    OUTPUT / "resumen_rendimiento_graficas.csv",
    index=False,
    encoding="utf-8-sig"
)

resource_summary.to_csv(
    OUTPUT / "resumen_recursos_graficas.csv",
    index=False,
    encoding="utf-8-sig"
)

print("Gráficas generadas correctamente:")
for path in sorted(OUTPUT.glob("*.png")):
    print(path.name, "-", path.stat().st_size, "bytes")

print("\nCondiciones de rendimiento:")
print(summary.to_string(index=False))

print("\nCondiciones de recursos:")
print(resource_summary.to_string(index=False))
