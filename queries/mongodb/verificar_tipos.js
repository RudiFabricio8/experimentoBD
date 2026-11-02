db = db.getSiblingDB("benchmark");

printjson(
    db.orders.aggregate([
        { $limit: 1 },
        {
            $project: {
                _id: 0,
                timestamp: { $type: "$timestamp" },
                payment_status: { $type: "$payment.status" },
                final_total: { $type: "$payment.final_total" }
            }
        }
    ]).toArray()
);
