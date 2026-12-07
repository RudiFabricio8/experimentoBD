db = db.getSiblingDB("benchmark");
db.orders.aggregate([
    {
        $unwind: "$items"
    },
    {
        $match: {
            "items.price": { $gt: 50 }
        }
    },
    {
        $group: {
            _id: {
                country: "$customer.geo.country",
                category: "$items.category"
            },
            total_amount: {
                $sum: {
                    $multiply: ["$items.qty", "$items.price"]
                }
            },
            average_revenue: {
                $avg: {
                    $multiply: ["$items.qty", "$items.price"]
                }
            },
            item_count: {
                $sum: 1
            }
        }
    },
    {
        $project: {
            _id: 0,
            country: "$_id.country",
            category: "$_id.category",
            total_amount: { $round: ["$total_amount", 2] },
            average_revenue: { $round: ["$average_revenue", 2] },
            item_count: 1
        }
    },
    {
        $sort: {
            country: 1,
            category: 1
        }
    }
], {
    allowDiskUse: false
}).forEach(printjson);
