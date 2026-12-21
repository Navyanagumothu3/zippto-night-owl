import duckdb
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

con = duckdb.connect("data/zippto.duckdb", read_only=True)

def show(title, table):
    print(f"\n== {title}")
    print(table if isinstance(table, str) else table.to_string(index=False))

# One row per ASSIGNED user (users who never ordered stay in, with zeros)
u = con.execute("""
WITH o AS (
  SELECT customer_id,
    count(*) FILTER (WHERE NOT since_launch) AS pre_orders,
    sum(gmv) FILTER (WHERE NOT since_launch) AS pre_gmv,
    count(*) FILTER (WHERE since_launch AND period = 'night') AS night_orders,
    count(*) FILTER (WHERE since_launch AND period = 'day') AS day_orders,
    sum(gmv) FILTER (WHERE since_launch AND period = 'night') AS night_gmv,
    sum(net_revenue - rider_cost - packaging_cost) FILTER (WHERE since_launch AND period = 'night') AS night_cm,
    sum(net_revenue - rider_cost - packaging_cost) FILTER (WHERE since_launch) AS total_cm,
    count(*) FILTER (WHERE since_launch AND period = 'night' AND order_date < DATE '2026-10-26') AS early,
    count(*) FILTER (WHERE since_launch AND period = 'night' AND order_date >= DATE '2026-10-26') AS late
  FROM orders GROUP BY customer_id)
SELECT a.customer_id, a.experiment_group AS grp, c.city, c.signup_date::DATE AS signup_date,
  o.* EXCLUDE (customer_id)
FROM assignment a
LEFT JOIN read_csv('data/customers.csv', header=true) c USING (customer_id)
LEFT JOIN o USING (customer_id)
ORDER BY a.customer_id
""").df()
nums = ["pre_orders", "pre_gmv", "night_orders", "day_orders", "night_gmv", "night_cm", "total_cm", "early", "late"]
u[nums] = u[nums].astype(float).fillna(0)
u["pre_active"] = (u.pre_orders > 0).astype(float)
u["converted"] = (u.night_orders > 0).astype(float)
u["signup_day"] = (pd.to_datetime(u.signup_date) - pd.Timestamp("2026-01-01")).dt.days
u["change"] = u.late - u.early

def row(name, c, f, diff, se, c_mean_for_lift=None):
    p = 2 * stats.norm.sf(abs(diff / se)) if se > 0 else np.nan
    return {"metric": name, "control": round(c, 4), "free": round(f, 4), "diff": round(diff, 4),
            "ci_low": round(diff - 1.96 * se, 4), "ci_high": round(diff + 1.96 * se, 4),
            "lift_pct": round(100 * diff / c, 2) if c > 0 else np.nan, "p_value": f"{p:.3g}"}

def mean_test(name, values):
    """Difference in per-user means (free minus control)."""
    c = values[u.grp == "control"]
    f = values[u.grp == "free_delivery"]
    se = np.sqrt(c.var() / len(c) + f.var() / len(f))
    return row(name, c.mean(), f.mean(), f.mean() - c.mean(), se)

def ratio_test(name, num, den):
    """Per-order metric. Users were randomised, so the variance is built from users (delta method)."""
    out = []
    for g in ["control", "free_delivery"]:
        x, y = u.loc[u.grp == g, num], u.loc[u.grp == g, den]
        r = x.sum() / y.sum()
        var = (x - r * y).var() / (len(x) * y.mean() ** 2)
        out.append((r, var))
    (c, vc), (f, vf) = out
    return row(name, c, f, f - c, np.sqrt(vc + vf))

# 1. Randomisation checks
n = u.grp.value_counts().sort_index()
show("1a sample ratio (expected 50/50)", f"{n.to_dict()}  p = {stats.chisquare(n).pvalue:.3g}")
show("1b pre-launch balance", pd.DataFrame([
    mean_test("orders per user", u.pre_orders),
    mean_test("% who ordered", u.pre_active),
    mean_test("GMV per user", u.pre_gmv),
    mean_test("signup day", u.signup_day)]))
mix = pd.crosstab(u.city, u.grp)
show("1c city mix", mix.reset_index())
print("p =", f"{stats.chi2_contingency(mix)[1]:.3g}")

# 2. Did free delivery actually happen?
show("2 delivery fee charged since launch", con.execute("""
SELECT experiment_group, period, count(*) AS orders, round(avg(delivery_fee), 2) AS avg_fee,
  round(100 * avg((delivery_fee = 0)::INT), 1) AS pct_free
FROM orders WHERE since_launch GROUP BY ALL ORDER BY ALL""").df())

# 3. Effects
show("3 effect of free delivery (margin is before the fixed store cost)", pd.DataFrame([
    mean_test("night conversion (share of users)", u.converted),
    mean_test("night orders per user", u.night_orders),
    ratio_test("night AOV", "night_gmv", "night_orders"),
    ratio_test("night margin per order", "night_cm", "night_orders"),
    mean_test("night margin per user", u.night_cm),
    mean_test("day orders per user", u.day_orders),
    mean_test("total margin per user", u.total_cm)]))

# 4. Novelty: does the lift fade week by week?
night = con.execute("""
SELECT customer_id, date_diff('day', DATE '2026-09-28', order_date) // 7 + 1 AS week, count(*) AS n
FROM orders WHERE since_launch AND period = 'night' GROUP BY ALL""").df()
weekly = []
for w in sorted(night.week.unique()):
    counts = night[night.week == w].set_index("customer_id").n
    weekly.append(mean_test(f"week {w}", u.customer_id.map(counts).fillna(0).astype(float)))
show("4a night orders per user by week", pd.DataFrame(weekly))
show("4b weeks 1-4 vs 5-8 (last row tests whether the gap changed)", pd.DataFrame([
    mean_test("weeks 1-4", u.early), mean_test("weeks 5-8", u.late),
    {**mean_test("change", u.change), "lift_pct": np.nan}]))  # a % of a near-zero change is meaningless

# 5. Unit economics by hour band and city
show("5 margin per order by city and hour band, since launch", con.execute("""
WITH x AS (
  SELECT city,
    CASE WHEN hr < 4 THEN '1 night 00-04' WHEN hr < 12 THEN '2 morning 06-12'
         WHEN hr < 17 THEN '3 afternoon 12-17' ELSE '4 evening 17-24' END AS band,
    gmv, discount, net_revenue, rider_cost, packaging_cost
  FROM orders WHERE since_launch),
a AS (
  SELECT coalesce(city, 'ALL') AS city, band, count(*) AS n, avg(gmv) AS gmv, avg(discount) AS disc,
    avg(net_revenue) AS rev, avg(rider_cost) AS rider, avg(packaging_cost) AS pack
  FROM x GROUP BY GROUPING SETS ((band), (city, band))),
s AS (
  SELECT coalesce(city, 'ALL') AS city, sum(cost) AS cost FROM night_cost GROUP BY GROUPING SETS ((), (city)))
SELECT a.city, band, n AS orders, round(gmv, 1) AS gmv, round(disc, 1) AS discount, round(rev, 1) AS net_rev,
  round(rider, 1) AS rider, round(pack, 1) AS packaging,
  round(CASE WHEN band LIKE '1%' THEN s.cost / n ELSE 0 END, 1) AS store,
  round(rev - rider - pack - CASE WHEN band LIKE '1%' THEN s.cost / n ELSE 0 END, 2) AS margin
FROM a JOIN s USING (city) ORDER BY a.city, band""").df())

show("6 night hours, before store cost", con.execute("""
SELECT hr, count(*) AS orders, round(avg(rider_cost), 1) AS rider,
  round(avg(net_revenue - rider_cost - packaging_cost), 2) AS margin_before_store
FROM orders WHERE since_launch AND period = 'night' GROUP BY hr ORDER BY hr""").df())

show("7 night-enabled stores", con.execute("""
WITH nights AS (SELECT max(nights) AS d FROM night_cost)
SELECT s.store_id, s.city, count(o.order_id) AS night_orders, round(count(o.order_id) / max(d), 1) AS per_night,
  round(coalesce(sum(o.net_revenue - o.rider_cost - o.packaging_cost), 0) - max(d) * 2300) AS total_margin
FROM stores s CROSS JOIN nights
LEFT JOIN orders o ON o.store_id = s.store_id AND o.since_launch AND o.period = 'night'
WHERE s.night_enabled GROUP BY s.store_id, s.city ORDER BY total_margin""").df())

# 8. Robustness: same effects after controlling for pre-launch differences between users
X = pd.get_dummies(u.city, drop_first=True).astype(float)
X["free"] = (u.grp == "free_delivery").astype(float)
for col in ["pre_orders", "pre_active", "signup_day"]:
    X[col] = u[col].astype(float)
X = sm.add_constant(X)
adjusted = []
for col in ["night_orders", "night_cm", "total_cm", "early", "late"]:
    m = sm.OLS(u[col], X).fit(cov_type="HC1")
    low, high = m.conf_int().loc["free"]
    adjusted.append({"metric": col, "adjusted_diff": round(m.params["free"], 4),
                     "ci_low": round(low, 4), "ci_high": round(high, 4), "p_value": f"{m.pvalues['free']:.3g}"})
show("8 adjusted effects (free minus control)", pd.DataFrame(adjusted))

# 9. Scenario: every user pays the night fee (control group scaled up to all users), 8 weeks
scale = len(u) / (u.grp == "control").sum()
show("9 night profit by city: today vs no free delivery", con.execute(f"""
WITH o AS (
  SELECT city, sum(net_revenue - rider_cost - packaging_cost) AS today,
    sum(net_revenue - rider_cost - packaging_cost) FILTER (WHERE experiment_group = 'control') * {scale} AS fee_all,
    count(*) FILTER (WHERE experiment_group = 'control') * {scale} AS fee_orders
  FROM orders WHERE since_launch AND period = 'night' GROUP BY city)
SELECT city, round(today - cost) AS today_profit, round(fee_orders / (stores * nights), 1) AS orders_per_store_night,
  round(fee_all - cost) AS no_free_delivery_profit
FROM o JOIN night_cost USING (city) ORDER BY no_free_delivery_profit DESC""").df())
