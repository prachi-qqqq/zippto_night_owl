WITH n AS (SELECT city, COUNT(*) AS orders, SUM(cm_before_store) AS cm
           FROM orders_margin WHERE is_post_launch AND is_night GROUP BY city),
     c AS (SELECT city, SUM(store_cost) AS cost FROM store_cost_hourly GROUP BY city)
SELECT n.city, n.orders, n.cm AS cm_before_store, COALESCE(c.cost,0) AS night_store_cost,
       (n.cm - COALESCE(c.cost,0)) / n.orders AS cm_per_night_order
FROM n LEFT JOIN c USING (city) ORDER BY cm_per_night_order ASC;
