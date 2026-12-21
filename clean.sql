-- Raw files
CREATE OR REPLACE TABLE raw_orders AS SELECT * FROM read_csv('data/orders.csv', header=true, all_varchar=true);
CREATE OR REPLACE TABLE stores AS SELECT store_id, city, lower(night_enabled) = 'true' AS night_enabled FROM read_csv('data/stores.csv', header=true, all_varchar=true);
CREATE OR REPLACE TABLE assignment AS SELECT * FROM read_csv('data/experiment_assignment.csv', header=true, all_varchar=true);
CREATE OR REPLACE TABLE rider_cost AS SELECT hour::INT AS hr, rider_cost_per_order::DOUBLE AS rider_cost FROM read_csv('data/cost_rider_by_hour.csv', header=true, all_varchar=true);

-- Fix 1: legacy_pos stamps (ending in Z) are UTC, so add 5h30m. Fix 2: one spelling per city
CREATE OR REPLACE TABLE standardised AS
SELECT * REPLACE (
  CASE lower(trim(city))
    WHEN 'blr' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'bengaluru' THEN 'Bengaluru'
    WHEN 'bombay' THEN 'Mumbai' WHEN 'mumbai' THEN 'Mumbai'
    WHEN 'gurgaon' THEN 'Gurugram' WHEN 'gurugram' THEN 'Gurugram'
    WHEN 'hyd' THEN 'Hyderabad' WHEN 'hyderabad' THEN 'Hyderabad' END AS city),
  CASE WHEN created_at LIKE '%Z'
       THEN strptime(created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL 330 MINUTE
       ELSE strptime(created_at, '%Y-%m-%d %H:%M:%S') END AS ts_ist
FROM raw_orders;

-- Fix 3: keep one row per order_id (refund rows have their own id ending in -R)
CREATE OR REPLACE TABLE deduped AS
SELECT * FROM standardised
QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY source_system) = 1;

-- Fix 4: drop test orders. Fix 5: turn refund rows into an amount linked to the parent order
CREATE OR REPLACE TABLE refunds AS
SELECT regexp_replace(order_id, '-R$', '') AS order_id, -gmv::DOUBLE AS refund_amt
FROM deduped WHERE status = 'REFUNDED' AND lower(is_test) = 'false';

-- Final table: delivered orders only. Refunds take the parent order's time, not the refund's
CREATE OR REPLACE TABLE orders AS
SELECT d.order_id, d.customer_id, d.store_id, d.city, d.ts_ist,
  d.ts_ist::DATE AS order_date, hour(d.ts_ist) AS hr,
  CASE WHEN hour(d.ts_ist) < 4 THEN 'night' ELSE 'day' END AS period,
  d.ts_ist >= TIMESTAMP '2026-09-28 00:00:00' AS since_launch,
  d.gmv::DOUBLE AS gmv, d.discount::DOUBLE AS discount, d.delivery_fee::DOUBLE AS delivery_fee,
  d.promised_minutes::DOUBLE AS promised_minutes, d.delivered_minutes::DOUBLE AS delivered_minutes,
  coalesce(r.refund_amt, 0) AS refund_amt, a.experiment_group,
  0.22 * (d.gmv::DOUBLE - d.discount::DOUBLE) + d.delivery_fee::DOUBLE AS net_revenue,
  c.rider_cost, 7.0 AS packaging_cost
FROM deduped d
LEFT JOIN refunds r USING (order_id)
LEFT JOIN assignment a USING (customer_id)
LEFT JOIN rider_cost c ON c.hr = hour(d.ts_ist)
WHERE d.status = 'DELIVERED' AND lower(d.is_test) = 'false';

-- Night store cost: every night-enabled store, every night since launch, even with no orders
CREATE OR REPLACE TABLE night_cost AS
SELECT city, count(*) AS stores,
  (SELECT date_diff('day', DATE '2026-09-28', max(order_date)) + 1 FROM orders) AS nights,
  count(*) * (SELECT date_diff('day', DATE '2026-09-28', max(order_date)) + 1 FROM orders) * 2300.0 AS cost
FROM stores WHERE night_enabled GROUP BY city
