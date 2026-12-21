WITH c AS (SELECT customer_id, COUNT(*) AS n FROM orders_clean WHERE is_post_launch AND is_night GROUP BY customer_id)
SELECT COUNT(*) AS night_customers, SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) AS repeaters,
       100.0 * AVG(CASE WHEN n >= 2 THEN 1 ELSE 0 END) AS repeat_rate_pct FROM c;
