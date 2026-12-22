import duckdb

con = duckdb.connect("data/zippto.duckdb", read_only=True)
# One row per delivered order. Night store cost (7 nights x Rs 2,300) is shared over that store-week's night orders,
# so margin stays correct under any dashboard filter. Customer IDs are replaced by numbers.
con.execute("""
COPY (
  WITH o AS (SELECT *, date_diff('day', DATE '2026-08-03', order_date) // 7 + 1 AS week FROM orders),
  s AS (SELECT store_id, week, count(*) AS n FROM o WHERE period = 'night' AND since_launch GROUP BY store_id, week)
  SELECT dense_rank() OVER (ORDER BY o.customer_id)::INT AS customer, o.city, o.store_id AS store,
    o.order_date AS date, o.week::INT AS week, o.hr::INT AS hr, o.experiment_group AS grp, o.gmv,
    (o.delivered_minutes <= o.promised_minutes)::INT AS on_time,
    o.net_revenue - o.rider_cost - o.packaging_cost
      - CASE WHEN o.period = 'night' AND o.since_launch THEN 7 * 2300.0 / s.n ELSE 0 END AS margin
  FROM o LEFT JOIN s ON s.store_id = o.store_id AND s.week = o.week
) TO 'dashboard_orders.parquet' (FORMAT parquet, COMPRESSION zstd)
""")
print(con.execute("""
  SELECT CASE WHEN hr < 4 THEN 'night' ELSE 'day' END AS period, count(*) AS orders, round(avg(margin), 2) AS margin_per_order
  FROM 'dashboard_orders.parquet' WHERE week >= 9 GROUP BY 1 ORDER BY 1""").df().to_string(index=False))
