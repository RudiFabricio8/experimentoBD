
import argparse
import json
import random
import time
import uuid
import hashlib
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "results" / "raw"
EVIDENCE_DIR = BASE_DIR / "evidence" / "dataset"

SEED = 20261031
CENT = Decimal("0.01")
NAMESPACE = uuid.UUID("12345678-1234-5678-1234-567812345678")

COUNTRIES = {
    "MX": {
        "states": {
            "Chiapas": ["Tuxtla Gutierrez", "San Cristobal de las Casas"],
            "Jalisco": ["Guadalajara", "Zapopan"],
            "CDMX": ["Ciudad de Mexico"],
            "Nuevo Leon": ["Monterrey", "San Nicolas"]
        },
        "zip": ["29000", "44100", "06000", "64000"]
    },
    "US": {
        "states": {
            "California": ["Los Angeles", "San Diego"],
            "Texas": ["Houston", "Austin"],
            "Florida": ["Miami", "Orlando"]
        },
        "zip": ["90001", "77001", "33101"]
    },
    "CO": {
        "states": {
            "Cundinamarca": ["Bogota"],
            "Antioquia": ["Medellin"]
        },
        "zip": ["110111", "050001"]
    },
    "ES": {
        "states": {
            "Madrid": ["Madrid"],
            "Cataluna": ["Barcelona"]
        },
        "zip": ["28001", "08001"]
    }
}

CATEGORIES = [
    "electronics", "clothing", "home", "books",
    "sports", "beauty", "toys", "automotive"
]

BRANDS = [
    "NovaTech", "UrbanStyle", "HomePlus", "Apex",
    "Vertex", "Lumina", "Core", "Evergreen"
]

METHODS = ["card", "paypal", "bank_transfer", "cash"]
STATUSES = ["completed", "pending", "failed", "cancelled"]
TIERS = ["basic", "silver", "gold", "platinum"]
SEGMENTS = ["retail", "business", "student", "enterprise"]
CHANNELS = ["web", "mobile", "store", "marketplace"]

USER_AGENTS = [
    "Mozilla/5.0 Chrome/120",
    "Mozilla/5.0 Firefox/121",
    "Mozilla/5.0 Safari/17",
    "Mozilla/5.0 Edge/120"
]


def money(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def iso_timestamp(rng):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    end = datetime(2027, 1, 1, tzinfo=timezone.utc)
    seconds = int((end - start).total_seconds())
    value = start + timedelta(seconds=rng.randrange(seconds))
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def create_order(index, rng, total_orders):
    order_uuid = str(
        uuid.uuid5(NAMESPACE, f"benchmark-order-{SEED}-{index}")
    )

    country = rng.choice(list(COUNTRIES.keys()))
    country_data = COUNTRIES[country]
    state = rng.choice(list(country_data["states"].keys()))
    city = rng.choice(country_data["states"][state])

    # Distribucion equilibrada de 2, 3 y 4 articulos.
    # Para 500000 ordenes se obtienen exactamente 1500000 articulos.
    balanced_count = total_orders // 3
    three_item_count = total_orders - (2 * balanced_count)

    if index < balanced_count:
        item_count = 2
    elif index < balanced_count + three_item_count:
        item_count = 3
    else:
        item_count = 4

    items = []

    subtotal = Decimal("0.00")
    tax_total = Decimal("0.00")
    discount_total = Decimal("0.00")

    for item_index in range(item_count):
        qty = rng.randint(1, 5)
        price = money(str(rng.uniform(5, 250)))
        tax_pct = rng.choice([0, 5, 8, 10, 16, 19, 21])

        line_subtotal = money(Decimal(qty) * price)
        line_tax = money(
            line_subtotal * Decimal(tax_pct) / Decimal(100)
        )

        discount_pct = rng.choice([0, 0, 0, 5, 10, 15])
        line_discount = money(
            line_subtotal * Decimal(discount_pct) / Decimal(100)
        )

        subtotal += line_subtotal
        tax_total += line_tax
        discount_total += line_discount

        items.append({
            "sku": f"SKU-{rng.randint(10000, 99999)}",
            "category": rng.choice(CATEGORIES),
            "brand": rng.choice(BRANDS),
            "qty": qty,
            "price": float(price),
            "tax_pct": tax_pct,
            "discounts": [discount_pct] if discount_pct else []
        })

    subtotal = money(subtotal)
    tax_total = money(tax_total)
    discount_total = money(discount_total)

    final_total = money(
        subtotal + tax_total - discount_total
    )

    latitude = round(rng.uniform(-55, 55), 6)
    longitude = round(rng.uniform(-120, 150), 6)

    payment_status = rng.choices(
        STATUSES,
        weights=[75, 12, 8, 5],
        k=1
    )[0]

    return {
        "order_id": order_uuid,
        "timestamp": iso_timestamp(rng),
        "customer": {
            "id": f"CUST-{rng.randint(1, 100000):06d}",
            "tier": rng.choice(TIERS),
            "segment": rng.choice(SEGMENTS),
            "geo": {
                "country": country,
                "state": state,
                "city": city,
                "zip": rng.choice(country_data["zip"]),
                "coordinates": {
                    "latitude": latitude,
                    "longitude": longitude
                }
            }
        },
        "items": items,
        "payment": {
            "method": rng.choice(METHODS),
            "status": payment_status,
            "transaction_id": f"TX-{index:09d}",
            "gateway_latency_ms": rng.randint(30, 1500),
            "totals": {
                "subtotal": float(subtotal),
                "tax": float(tax_total),
                "discount": float(discount_total)
            },
            "final_total": float(final_total)
        },
        "metadata": {
            "channel": rng.choice(CHANNELS),
            "user_agent": rng.choice(USER_AGENTS),
            "session_id": str(
                uuid.uuid5(NAMESPACE, f"session-{index}")
            ),
            "flags": {
                "priority": rng.choice([True, False]),
                "gift": rng.choice([True, False]),
                "reviewed": rng.choice([True, False])
            }
        }
    }


def validate_order(order):
    required = [
        "order_id",
        "timestamp",
        "customer",
        "items",
        "payment",
        "metadata"
    ]

    for field in required:
        if field not in order:
            raise ValueError(f"Campo faltante: {field}")

    uuid.UUID(order["order_id"])

    if len(order["items"]) not in (2, 3, 4):
        raise ValueError("Cantidad de items no valida")

    totals = order["payment"]["totals"]

    expected = money(
        Decimal(str(totals["subtotal"]))
        + Decimal(str(totals["tax"]))
        - Decimal(str(totals["discount"]))
    )

    actual = money(
        Decimal(str(order["payment"]["final_total"]))
    )

    if expected != actual:
        raise ValueError("Inconsistencia en payment.final_total")

    for item in order["items"]:
        if item["qty"] <= 0 or item["price"] <= 0:
            raise ValueError("Cantidad o precio no valido")

        if not 0 <= item["tax_pct"] <= 100:
            raise ValueError("Impuesto fuera de rango")

    datetime.fromisoformat(
        order["timestamp"].replace("Z", "+00:00")
    )


def main():
    parser = argparse.ArgumentParser(
        description="Generador reproducible de ordenes JSON para benchmark"
    )

    parser.add_argument("--count", type=int, default=500000)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--output", default="orders.jsonl")

    args = parser.parse_args()

    if args.count < 1:
        raise ValueError("count debe ser mayor que cero")

    rng = random.Random(args.seed)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

    output_path = OUTPUT_DIR / args.output

    started = time.perf_counter()
    total_items = 0
    completed = 0

    print(f"Generando {args.count:,} ordenes...")
    print(f"Semilla: {args.seed}")
    print(f"Destino: {output_path}")

    with output_path.open(
        "w",
        encoding="utf-8",
        newline="\n"
    ) as file:

        for index in range(args.count):
            order = create_order(index, rng, args.count)
            validate_order(order)

            file.write(
                json.dumps(
                    order,
                    ensure_ascii=False,
                    separators=(",", ":")
                ) + "\n"
            )

            total_items += len(order["items"])
            completed += 1

            if completed % 10000 == 0:
                print(
                    f"Progreso: {completed:,}/{args.count:,}"
                )

    elapsed = round(time.perf_counter() - started, 3)

    average_items = total_items / completed
    file_size = output_path.stat().st_size

    sha256 = hashlib.sha256()

    with output_path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            sha256.update(chunk)

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "seed": args.seed,
        "orders": completed,
        "items": total_items,
        "average_items_per_order": average_items,
        "output_file": str(output_path),
        "file_size_bytes": file_size,
        "generation_seconds": elapsed,
        "sha256": sha256.hexdigest(),
        "validation": "passed",
        "final_total_rule": "subtotal + tax - discount",
        "format": "JSON Lines"
    }

    manifest_path = (
        EVIDENCE_DIR /
        f"{Path(args.output).stem}_manifest.json"
    )

    manifest_path.write_text(
        json.dumps(
            manifest,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print("\nGENERACION FINALIZADA")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    print(f"\nManifiesto: {manifest_path}")


if __name__ == "__main__":
    main()
