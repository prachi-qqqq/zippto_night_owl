WITH s AS (SELECT city, SUM(gmv) AS gmv FROM orders_clean WHERE is_post_launch GROUP BY city),
     r AS (SELECT o.city, SUM(f.refund_amount) AS refunds
           FROM refunds_clean f JOIN orders_clean o ON o.order_id = f.order_id
           WHERE o.is_post_launch GROUP BY o.city)
SELECT s.city, s.gmv, COALESCE(r.refunds,0) AS refunds,
       s.gmv + COALESCE(r.refunds,0) AS net_gmv,
       RANK() OVER (ORDER BY s.gmv + COALESCE(r.refunds,0) DESC) AS rank
FROM s LEFT JOIN r USING (city) ORDER BY rank;
