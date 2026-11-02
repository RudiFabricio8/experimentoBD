SELECT
    o.data->'customer'->'geo'->>'country' AS country,
    item->>'category' AS category,
    ROUND(
        SUM(
            (item->>'qty')::numeric *
            (item->>'price')::numeric
        ),
        2
    ) AS total_amount,
    ROUND(
        AVG((item->>'price')::numeric),
        2
    ) AS average_price,
    COUNT(*) AS item_count
FROM orders AS o
CROSS JOIN LATERAL jsonb_array_elements(o.data->'items') AS elements(item)
WHERE (item->>'price')::numeric > 50
GROUP BY
    o.data->'customer'->'geo'->>'country',
    item->>'category'
ORDER BY
    country,
    category;
