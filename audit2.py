import duckdb

con = duckdb.connect()
con.execute("create view raw as select * from read_csv('data/orders.csv', header=true, all_varchar=true)")
con.execute("""
create view o as select *,
  case when created_at like '%Z'
       then strptime(created_at, '%Y-%m-%dT%H:%M:%SZ') + interval 330 minute
       else strptime(created_at, '%Y-%m-%d %H:%M:%S') end as ts_ist,
  case lower(trim(city))
       when 'blr' then 'Bengaluru' when 'bangalore' then 'Bengaluru' when 'bengaluru' then 'Bengaluru'
       when 'bombay' then 'Mumbai' when 'mumbai' then 'Mumbai'
       when 'gurgaon' then 'Gurugram' when 'gurugram' then 'Gurugram'
       when 'hyd' then 'Hyderabad' when 'hyderabad' then 'Hyderabad' end as city_clean
from raw""")

def q(title, sql):
    print("\n==", title)
    print(con.execute(sql).df().to_string(index=False))

q("A order id formats by status", """
select status, regexp_replace(order_id, '[0-9]', '9', 'g') fmt, count(*) n from o group by 1, 2 order by 1, 2""")

print("\n== A2 sample refund rows")
print(con.execute("select * from raw where status = 'REFUNDED' order by order_id limit 3").df().T.to_string())

q("B repeated ids after fixing time and city (refunds excluded)", """
with g as (
  select order_id, count(distinct ts_ist) t, count(distinct city_clean) c,
         date_diff('second', min(ts_ist), max(ts_ist)) gap_s
  from o where status <> 'REFUNDED' group by 1 having count(*) > 1)
select count(*) ids, count(*) filter (where t > 1) time_still_differs,
       count(*) filter (where c > 1) city_still_differs, max(gap_s) max_gap_s from g""")

q("C refund duplicates", """
with r as (select * from raw where status = 'REFUNDED')
select (select count(*) from r) - (select count(*) from (select distinct * from r)) exact_dupes,
       (select count(*) from (select order_id from r group by 1 having count(distinct gmv) > 1)) ids_with_different_amounts""")

q("D discount over gmv", """
select is_test, count(*) n, min(gmv::double) min_gmv, max(gmv::double) max_gmv,
       min(discount::double) min_disc, max(discount::double) max_disc,
       count(distinct promo_code) promos
from o where status <> 'REFUNDED' and discount::double > gmv::double group by 1""")

q("E1 orders by IST hour", """
select hour(ts_ist) h, count(*) n, min(ts_ist::date) first_day, max(ts_ist::date) last_day
from o where status <> 'REFUNDED' group by 1 order by 1""")

q("E2 last days", """
select ts_ist::date d, count(*) n, count(*) filter (where hour(ts_ist) < 4) night
from o where status <> 'REFUNDED' and ts_ist >= '2026-11-20' group by 1 order by 1""")
