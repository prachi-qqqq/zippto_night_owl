SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS segment,
       100.0 * AVG(CASE WHEN on_time THEN 1 ELSE 0 END) AS on_time_pct, COUNT(*) AS orders_counted
FROM orders_clean WHERE is_post_launch AND on_time IS NOT NULL GROUP BY is_night ORDER BY segment DESC;
