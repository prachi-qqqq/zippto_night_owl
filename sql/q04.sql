SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS segment, AVG(gmv) AS aov, COUNT(*) AS orders
FROM orders_clean WHERE is_post_launch GROUP BY is_night ORDER BY segment DESC;
