db = db.getSiblingDB("benchmark");

db.orders.find(
    {
        "payment.status": "completed",
        "timestamp": {
            $gte: "2026-01-01T00:00:00Z"
        }
    },
    {
        _id: 0,
        order_id: 1,
        "customer.id": 1,
        "payment.final_total": 1
    }
).sort(
    {
        "payment.final_total": -1,
        "order_id": 1
    }
).limit(1000).forEach(printjson);
