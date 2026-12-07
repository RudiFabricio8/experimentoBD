from __future__ import annotations
import json, math, sys
from datetime import datetime, timezone
from pathlib import Path
import psycopg
from pymongo import MongoClient
import benchmark_runner_formal as runner

ROOT = Path(__file__).resolve().parent.parent

def main():
    env = runner.load_env()
    client = MongoClient("127.0.0.1", 27017, username=env["MONGO_USER"],
                         password=env["MONGO_PASSWORD"], authSource="admin")
    pg = psycopg.connect(host="127.0.0.1", port=5433, dbname=env["POSTGRES_DB"],
                         user=env["POSTGRES_USER"], password=env["POSTGRES_PASSWORD"],
                         connect_timeout=15)
    try:
        collection = client["benchmark"]["orders"]
        checks = {}
        for query in ("Q1", "Q2"):
            mongo_rows = runner.execute_mongodb(collection, query, "constrained")
            sql = runner.load_query("postgresql", query)
            with pg.cursor() as cursor:
                if query == "Q2":
                    cursor.execute("SELECT set_config('work_mem', '4MB', false)")
                cursor.execute(sql)
                columns = [d.name for d in cursor.description]
                pg_rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
            if query == "Q1":
                def normalize_mongo(row):
                    return (row["country"], row["category"], round(float(row["total_amount"]), 2),
                            round(float(row["average_revenue"]), 2), int(row["item_count"]))
                def normalize_pg(row):
                    return (row["country"], row["category"], round(float(row["total_amount"]), 2),
                            round(float(row["average_revenue"]), 2), int(row["item_count"]))
                left = sorted(map(normalize_mongo, mongo_rows))
                right = sorted(map(normalize_pg, pg_rows))
                equal = len(left) == len(right) and all(
                    a[:2] == b[:2] and a[4] == b[4]
                    and math.isclose(a[2], b[2], rel_tol=0, abs_tol=0.01)
                    and math.isclose(a[3], b[3], rel_tol=0, abs_tol=0.01)
                    for a, b in zip(left, right)
                )
            else:
                def normalize_mongo(row):
                    return (row["order_id"], row["customer"]["id"],
                            round(float(row["payment"]["final_total"]), 2))
                def normalize_pg(row):
                    return (row["order_id"], row["customer_id"],
                            round(float(row["final_total"]), 2))
                left = list(map(normalize_mongo, mongo_rows))
                right = list(map(normalize_pg, pg_rows))
                equal = len(left) == len(right) and all(
                    a[0] == b[0] and a[1] == b[1]
                    and math.isclose(a[2], b[2], rel_tol=0, abs_tol=0.01)
                    for a, b in zip(left, right)
                )
            checks[query] = {"mongodb_rows": len(mongo_rows), "postgresql_rows": len(pg_rows),
                             "equivalent": equal}
            print(query, json.dumps(checks[query]))
            if not equal:
                raise RuntimeError(f"Las salidas de {query} no son equivalentes.")
        report = {"checked_at_utc": datetime.now(timezone.utc).isoformat(),
                  "dataset_sha256": json.loads((ROOT/"evidence/dataset/orders_manifest.json").read_text(encoding="utf-8"))["sha256"],
                  "checks": checks, "status": "success"}
        out = ROOT/"evidence/benchmark/query_equivalence.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(report, indent=2, ensure_ascii=False))
    finally:
        client.close()
        pg.close()

if __name__ == "__main__":
    try: main()
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
