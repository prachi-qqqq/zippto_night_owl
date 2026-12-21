SELECT 100.0 * AVG(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_share_pct,
       SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders, COUNT(*) AS total_orders
FROM orders_clean WHERE is_post_launch;
