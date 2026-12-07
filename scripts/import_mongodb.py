from __future__ import annotations
import hashlib, json, sys, time
from datetime import datetime, timezone
from pathlib import Path
from pymongo import MongoClient, ASCENDING

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "results" / "raw" / "orders.jsonl"
MANIFEST = ROOT / "evidence" / "dataset" / "mongodb_import_manifest.json"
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

def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()

def main():
    env = read_env()
    if not DATASET.is_file():
        raise FileNotFoundError(DATASET)
    if not {"MONGO_USER", "MONGO_PASSWORD"} <= env.keys():
        raise RuntimeError("Faltan credenciales MongoDB en .env.")
    digest = file_sha256(DATASET)
    started = datetime.now(timezone.utc)
    tick = time.perf_counter()
    client = MongoClient("127.0.0.1", 27017, username=env["MONGO_USER"],
                         password=env["MONGO_PASSWORD"], authSource="admin")
    collection = client["benchmark"]["orders"]
    try:
        existing = collection.count_documents({})
        if existing:
            raise RuntimeError(f"orders ya contiene {existing:,} documentos; se evita duplicar la carga.")
        batch, inserted = [], 0
        with DATASET.open("r", encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if not line.strip():
                    raise ValueError(f"Línea vacía: {n}")
                batch.append(json.loads(line))
                if len(batch) == BATCH_SIZE:
                    collection.insert_many(batch, ordered=True)
                    inserted += len(batch); batch.clear()
                    if inserted % 50_000 == 0:
                        print(f"Insertados: {inserted:,}", flush=True)
            if batch:
                collection.insert_many(batch, ordered=True)
                inserted += len(batch)
        if inserted != EXPECTED:
            raise RuntimeError(f"Se esperaban {EXPECTED:,}; se importaron {inserted:,}.")
        collection.create_index([("timestamp", ASCENDING)], name="idx_timestamp")
        collection.create_index([("order_id", ASCENDING)], name="idx_order_id")
        verified = collection.count_documents({})
        if verified != EXPECTED:
            raise RuntimeError(f"Conteo verificado inesperado: {verified:,}")
        manifest = {
            "engine": "MongoDB", "database": "benchmark", "collection": "orders",
            "dataset": str(DATASET.relative_to(ROOT)), "dataset_size_bytes": DATASET.stat().st_size,
            "dataset_sha256": digest, "expected_documents": EXPECTED,
            "inserted_documents": inserted, "verified_documents": verified,
            "indexes": ["idx_timestamp", "idx_order_id"],
            "started_at_utc": started.isoformat(), "finished_at_utc": datetime.now(timezone.utc).isoformat(),
            "duration_seconds": round(time.perf_counter() - tick, 3), "status": "success"
        }
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(manifest, indent=2, ensure_ascii=False))
    finally:
        client.close()

if __name__ == "__main__":
    try: main()
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr); sys.exit(1)
