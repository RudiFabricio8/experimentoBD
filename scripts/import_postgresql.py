import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb


ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "results" / "raw" / "orders.jsonl"
MANIFEST = ROOT / "evidence" / "dataset" / "postgresql_import_manifest.json"

BATCH_SIZE = 1000
EXPECTED_DOCUMENTS = 500_000


def calculate_sha256(path):
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def main():
    if not DATASET.is_file():
        raise FileNotFoundError(f"No existe el dataset: {DATASET}")

    password = os.environ.get("POSTGRES_PASSWORD")
    if not password:
        raise RuntimeError("No se encontró POSTGRES_PASSWORD en el entorno.")

    file_hash = calculate_sha256(DATASET)
    file_size = DATASET.stat().st_size

    print("Dataset:", DATASET)
    print("Tamaño:", file_size, "bytes")
    print("SHA256:", file_hash)
    print("Preparando conexión...")

    started_at = datetime.now(timezone.utc)
    start = time.perf_counter()
    inserted = 0

    connection = psycopg.connect(
        host="127.0.0.1",
        port=5433,
        dbname="benchmark",
        user="benchmark_user",
        password=password,
        connect_timeout=15,
    )

    try:
        with connection:
            with connection.cursor() as cursor:
                batch = []

                with DATASET.open("r", encoding="utf-8") as file:
                    for line_number, line in enumerate(file, start=1):
                        if not line.strip():
                            raise ValueError(
                                f"Línea vacía detectada: {line_number}"
                            )

                        document = json.loads(line)
                        batch.append((Jsonb(document),))

                        if len(batch) >= BATCH_SIZE:
                            cursor.executemany(
                                "INSERT INTO orders (data) VALUES (%s)",
                                batch,
                            )
                            inserted += len(batch)
                            batch.clear()

                            if inserted % 50_000 == 0:
                                print(f"Insertados: {inserted:,}")

                    if batch:
                        cursor.executemany(
                            "INSERT INTO orders (data) VALUES (%s)",
                            batch,
                        )
                        inserted += len(batch)

                if inserted != EXPECTED_DOCUMENTS:
                    raise RuntimeError(
                        f"Se esperaban {EXPECTED_DOCUMENTS:,} documentos "
                        f"y se procesaron {inserted:,}."
                    )

                cursor.execute("SELECT COUNT(*) FROM orders;")
                database_count = cursor.fetchone()[0]

                if database_count != EXPECTED_DOCUMENTS:
                    raise RuntimeError(
                        f"Conteo inesperado en orders: {database_count:,}"
                    )

    finally:
        connection.close()

    duration = time.perf_counter() - start
    finished_at = datetime.now(timezone.utc)

    manifest = {
        "engine": "PostgreSQL",
        "version": "16.15",
        "database": "benchmark",
        "table": "orders",
        "column": "data",
        "format": "JSONB",
        "dataset": str(DATASET.relative_to(ROOT)),
        "dataset_size_bytes": file_size,
        "dataset_sha256": file_hash,
        "expected_documents": EXPECTED_DOCUMENTS,
        "inserted_documents": inserted,
        "verified_documents": database_count,
        "batch_size": BATCH_SIZE,
        "started_at_utc": started_at.isoformat(),
        "finished_at_utc": finished_at.isoformat(),
        "duration_seconds": round(duration, 3),
        "status": "success",
    }

    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\nIMPORTACIÓN COMPLETADA")
    print("Documentos insertados:", f"{inserted:,}")
    print("Documentos verificados:", f"{database_count:,}")
    print("Duración:", f"{duration:.2f} segundos")
    print("Manifiesto:", MANIFEST)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("\nERROR:", error, file=sys.stderr)
        sys.exit(1)
