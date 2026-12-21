WITH n AS (SELECT COUNT(*) AS orders, SUM(cm_before_store) AS cm FROM orders_margin WHERE is_post_launch AND is_night),
     d AS (SELECT COUNT(*) AS orders, SUM(cm_before_store) AS cm FROM orders_margin WHERE is_post_launch AND NOT is_night),
     c AS (SELECT SUM(store_cost) AS cost FROM store_cost_hourly)
SELECT 'night' AS segment, n.orders, n.cm AS cm_before_store, c.cost AS night_store_cost,
       (n.cm - c.cost) / n.orders AS cm_per_order FROM n, c
UNION ALL
SELECT 'day', d.orders, d.cm, 0.0, d.cm / d.orders FROM d;
