SELECT COUNT(*) AS delivered_orders, COUNT(DISTINCT order_id) AS distinct_orders FROM orders_clean;
