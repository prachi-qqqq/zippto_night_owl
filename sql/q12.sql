WITH a AS (SELECT exp_group, COUNT(*) AS assigned_users FROM assignment GROUP BY exp_group),
     n AS (SELECT s.exp_group, COUNT(*) AS night_orders
           FROM orders_clean o JOIN assignment s ON s.customer_id = o.customer_id
           WHERE o.is_post_launch AND o.is_night GROUP BY s.exp_group)
SELECT a.exp_group, a.assigned_users, COALESCE(n.night_orders,0) AS night_orders,
       COALESCE(n.night_orders,0) * 1.0 / a.assigned_users AS night_orders_per_assigned_user
FROM a LEFT JOIN n USING (exp_group) ORDER BY exp_group;
