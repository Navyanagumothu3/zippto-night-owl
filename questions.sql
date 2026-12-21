-- M1 row counts before and after
SELECT (SELECT count(*) FROM raw_orders) AS raw_rows,
  (SELECT count(*) FROM raw_orders) - (SELECT count(*) FROM deduped) AS duplicates_removed,
  (SELECT count(*) FROM deduped WHERE status <> 'REFUNDED' AND lower(is_test) = 'false') AS clean_orders_all_status,
  (SELECT count(*) FROM deduped WHERE status <> 'REFUNDED' AND lower(is_test) = 'true') AS test_removed,
  (SELECT count(*) FROM deduped WHERE status = 'CANCELLED' AND lower(is_test) = 'false') AS cancelled,
  (SELECT count(*) FROM refunds) AS refund_rows;

-- Checks (all three should be 0)
SELECT (SELECT count(*) FROM refunds WHERE order_id NOT IN (SELECT order_id FROM orders)) AS refunds_without_delivered_order,
  (SELECT count(*) FROM orders o JOIN stores s USING (store_id) WHERE o.city <> s.city) AS city_mismatch,
  (SELECT count(*) FROM orders o JOIN stores s USING (store_id) WHERE o.period = 'night' AND NOT s.night_enabled) AS night_orders_at_day_stores;

-- Q1 delivered orders after cleaning
SELECT count(*) AS delivered_orders FROM orders;

-- Q2 net GMV by city since launch
SELECT city, round(sum(gmv) - sum(refund_amt), 2) AS net_gmv FROM orders WHERE since_launch GROUP BY city ORDER BY net_gmv DESC;

-- Q3 night share of orders since launch
SELECT round(100.0 * count(*) FILTER (WHERE period = 'night') / count(*), 2) AS night_share_pct FROM orders WHERE since_launch;

-- Q4 average order value
SELECT period, round(avg(gmv), 2) AS aov FROM orders WHERE since_launch GROUP BY period ORDER BY period;

-- Q5 on-time percentage
SELECT period, round(100.0 * avg((delivered_minutes <= promised_minutes)::INT), 2) AS on_time_pct FROM orders WHERE since_launch GROUP BY period ORDER BY period;

-- Q6 contribution margin per order (plus a stricter version that also subtracts refunds)
WITH m AS (
  SELECT period, count(*) AS n, sum(net_revenue - rider_cost - packaging_cost) AS before_store, sum(refund_amt) AS refunds
  FROM orders WHERE since_launch GROUP BY period)
SELECT period, n AS orders,
  round((before_store - CASE WHEN period = 'night' THEN (SELECT sum(cost) FROM night_cost) ELSE 0 END) / n, 2) AS cm_per_order,
  round((before_store - refunds - CASE WHEN period = 'night' THEN (SELECT sum(cost) FROM night_cost) ELSE 0 END) / n, 2) AS cm_after_refunds
FROM m ORDER BY period;

-- Q7 night margin per order by city
SELECT o.city, count(*) AS night_orders, max(n.stores) AS stores, max(n.nights) AS nights,
  round((sum(o.net_revenue - o.rider_cost - o.packaging_cost) - max(n.cost)) / count(*), 2) AS cm_per_night_order
FROM orders o JOIN night_cost n USING (city)
WHERE o.since_launch AND o.period = 'night' GROUP BY o.city ORDER BY cm_per_night_order;

-- Q8 night repeat rate
WITH c AS (SELECT customer_id, count(*) AS n FROM orders WHERE since_launch AND period = 'night' GROUP BY customer_id)
SELECT round(100.0 * count(*) FILTER (WHERE n >= 2) / count(*), 2) AS night_repeat_pct FROM c;

-- Q9 refund rate
SELECT period, round(100.0 * sum(refund_amt) / sum(gmv), 3) AS refund_rate_pct FROM orders WHERE since_launch GROUP BY period ORDER BY period;

-- Q10 duplicate rows removed (orders vs refund rows)
WITH x AS (SELECT order_id, count(*) - 1 AS extra FROM raw_orders GROUP BY order_id)
SELECT sum(extra) AS total, sum(extra) FILTER (WHERE order_id NOT LIKE '%-R') AS order_rows, sum(extra) FILTER (WHERE order_id LIKE '%-R') AS refund_rows FROM x;

-- Q11 raw rows stamped in UTC
SELECT count(*) AS utc_rows FROM raw_orders WHERE created_at LIKE '%Z';

-- Q12 night orders per assigned user since launch
WITH users AS (SELECT experiment_group, count(*) AS users FROM assignment GROUP BY experiment_group),
n AS (SELECT experiment_group, count(*) AS orders FROM orders WHERE since_launch AND period = 'night' GROUP BY experiment_group),
r AS (SELECT experiment_group, users, orders, orders * 1.0 / users AS per_user FROM users JOIN n USING (experiment_group))
SELECT experiment_group, users, orders, round(per_user, 4) AS night_orders_per_user,
  round(100 * (per_user / (SELECT per_user FROM r WHERE experiment_group = 'control') - 1), 2) AS lift_pct
FROM r ORDER BY experiment_group
