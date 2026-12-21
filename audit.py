import duckdb

con = duckdb.connect()
for view, name in [("o", "orders"), ("c", "customers"), ("s", "stores"),
                   ("r", "riders"), ("e", "experiment_assignment")]:
    con.execute(f"create view {view} as select * from read_csv('data/{name}.csv', header=true, all_varchar=true)")

def q(title, sql):
    print("\n==", title)
    print(con.execute(sql).df().to_string(index=False))

q("1 rows and ids", "select count(*) n_rows, count(distinct order_id) ids from o")

q("2 timestamp formats by source", """
select source_system, regexp_replace(created_at, '[0-9]', '9', 'g') fmt,
       count(*) n_rows, min(created_at) first_ts, max(created_at) last_ts
from o group by 1, 2 order by 1, 2""")

q("3 status and gmv range", """
select status, count(*) n_rows, min(gmv::double) min_gmv, max(gmv::double) max_gmv
from o group by 1 order by 1""")

q("4 city spellings", "select '[' || coalesce(city, 'NULL') || ']' city, count(*) n_rows from o group by 1 order by 1")

q("5 test flag", """
select is_test, count(*) n_rows, count(distinct customer_id) customers,
       min(gmv::double) min_gmv, max(gmv::double) max_gmv
from o group by 1 order by 1""")

q("6 exact duplicate rows", "select (select count(*) from o) - (select count(*) from (select distinct * from o)) extra_rows")

q("7 repeated order ids (refunds excluded): what differs", """
with g as (
  select order_id, count(*) n,
         count(distinct customer_id) cust, count(distinct created_at) ts,
         count(distinct city) city, count(distinct source_system) src,
         count(distinct status) st, count(distinct gmv) gmv
  from o where status <> 'REFUNDED' group by 1 having count(*) > 1)
select count(*) ids, sum(n - 1) extra_rows,
       count(*) filter (where cust > 1) diff_customer,
       count(*) filter (where ts > 1) diff_time,
       count(*) filter (where city > 1) diff_city,
       count(*) filter (where src > 1) diff_source,
       count(*) filter (where st > 1) diff_status,
       count(*) filter (where gmv > 1) diff_gmv
from g""")

q("8 refunds", """
with d as (select order_id, min(created_at) ts from o where status = 'DELIVERED' group by 1),
     f as (select order_id, created_at ts from o where status = 'REFUNDED')
select count(*) refund_rows, count(distinct f.order_id) ids,
       count(*) filter (where d.order_id is null) no_delivered_parent,
       count(*) filter (where f.ts <> d.ts) time_differs_from_parent
from f left join d on f.order_id = d.order_id""")

q("9 integrity checks", """
select
  count(*) filter (where customer_id not in (select customer_id from c)) unknown_customer,
  count(*) filter (where store_id not in (select store_id from s)) unknown_store,
  count(*) filter (where rider_id not in (select rider_id from r)) unknown_rider,
  count(*) filter (where status = 'DELIVERED' and delivered_minutes is null) delivered_no_minutes,
  count(*) filter (where status <> 'REFUNDED' and gmv::double <= 0) non_positive_gmv,
  count(*) filter (where discount::double > gmv::double and status <> 'REFUNDED') discount_over_gmv
from o""")

q("10 order city vs store city", """
select count(*) mismatched from o join s using (store_id)
where lower(trim(o.city)) <> lower(trim(s.city))""")

q("11 experiment and stores", """
select experiment_group, count(*) users, min(assigned_at) first_a, max(assigned_at) last_a
from e group by 1 order by 1""")

q("12 night-enabled stores", "select night_enabled, count(*) stores from s group by 1")
