from __future__ import annotations
import hashlib, json, sys, time, uuid
from datetime import datetime, timezone
from pathlib import Path
import psycopg
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "results" / "raw" / "orders.jsonl"
MANIFEST = ROOT / "evidence" / "dataset" / "postgresql_import_manifest.json"
EXPECTED = 500_000
BATCH_SIZE = 1000

def read_env():
    values = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values

def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()

def main():
    env = read_env()
    if not DATASET.is_file():
        raise FileNotFoundError(DATASET)
    required = {"POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"}
    if required - env.keys():
        raise RuntimeError("Faltan credenciales PostgreSQL en .env.")
    digest = sha256(DATASET)
    started = datetime.now(timezone.utc)
    tick = time.perf_counter()
    inserted = 0
    with psycopg.connect(host="127.0.0.1", port=5433, dbname=env["POSTGRES_DB"],
                         user=env["POSTGRES_USER"], password=env["POSTGRES_PASSWORD"],
                         connect_timeout=15) as conn:
        with conn.cursor() as cur:
            cur.execute("CREATE TABLE IF NOT EXISTS orders (id UUID PRIMARY KEY, data JSONB NOT NULL)")
            cur.execute("SELECT COUNT(*) FROM orders")
            existing = cur.fetchone()[0]
            if existing:
                raise RuntimeError(f"orders ya contiene {existing:,} filas; se evita duplicar la carga.")
            batch = []
            with DATASET.open("r", encoding="utf-8") as f:
                for n, line in enumerate(f, 1):
                    if not line.strip():
                        raise ValueError(f"Línea vacía: {n}")
                    doc = json.loads(line)
                    batch.append((uuid.UUID(doc["order_id"]), Jsonb(doc)))
                    if len(batch) == BATCH_SIZE:
                        cur.executemany("INSERT INTO orders (id, data) VALUES (%s, %s)", batch)
                        inserted += len(batch)
                        batch.clear()
                        if inserted % 50_000 == 0:
                            print(f"Insertados: {inserted:,}", flush=True)
                if batch:
                    cur.executemany("INSERT INTO orders (id, data) VALUES (%s, %s)", batch)
                    inserted += len(batch)
            if inserted != EXPECTED:
                raise RuntimeError(f"Se esperaban {EXPECTED:,}; se procesaron {inserted:,}.")
            cur.execute("CREATE INDEX idx_timestamp ON orders ((data->>'timestamp'))")
            cur.execute("ANALYZE orders")
            cur.execute("SELECT COUNT(*) FROM orders")
            verified = cur.fetchone()[0]
            if verified != EXPECTED:
                raise RuntimeError(f"Conteo verificado inesperado: {verified:,}")
    manifest = {
        "engine": "PostgreSQL", "version": "16.15", "database": env["POSTGRES_DB"],
        "table": "orders", "column": "data", "format": "JSONB",
        "dataset": str(DATASET.relative_to(ROOT)), "dataset_size_bytes": DATASET.stat().st_size,
        "dataset_sha256": digest, "expected_documents": EXPECTED,
        "inserted_documents": inserted, "verified_documents": verified,
        "indexes": ["orders_pkey", "idx_timestamp"], "batch_size": BATCH_SIZE,
        "started_at_utc": started.isoformat(), "finished_at_utc": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": round(time.perf_counter() - tick, 3), "status": "success"
    }
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    try: main()
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr); sys.exit(1)
