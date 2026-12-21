WITH g AS (SELECT is_night, SUM(gmv) AS gmv FROM orders_clean WHERE is_post_launch GROUP BY is_night),
     r AS (SELECT o.is_night, -SUM(f.refund_amount) AS refunded
           FROM refunds_clean f JOIN orders_clean o ON o.order_id = f.order_id
           WHERE o.is_post_launch GROUP BY o.is_night)
SELECT CASE WHEN g.is_night THEN 'night' ELSE 'day' END AS segment, g.gmv,
       COALESCE(r.refunded,0) AS refunded_gmv,
       100.0 * COALESCE(r.refunded,0) / g.gmv AS refund_rate_pct
FROM g LEFT JOIN r USING (is_night) ORDER BY segment DESC;
