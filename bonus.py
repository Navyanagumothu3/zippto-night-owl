import duckdb
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

con = duckdb.connect("data/zippto.duckdb", read_only=True)

def show(title, table):
    print(f"\n== {title}")
    print(table if isinstance(table, str) else table.to_string(index=False))

# ---------- Bonus 1: do night users also order more during the day? ----------
# Compare day orders per user over the 8 weeks before launch and the 8 weeks after, for users who did
# and did not order at night after launch. Differences in level are removed by looking at each user's change.
u = con.execute("""
WITH d AS (
  SELECT customer_id,
    count(*) FILTER (WHERE period = 'day' AND NOT since_launch) AS day_pre,
    count(*) FILTER (WHERE period = 'day' AND since_launch) AS day_post,
    count(*) FILTER (WHERE period = 'night' AND since_launch) AS night_post
  FROM orders GROUP BY customer_id)
SELECT a.customer_id, a.experiment_group AS grp,
  coalesce(day_pre, 0) AS day_pre, coalesce(day_post, 0) AS day_post, coalesce(night_post, 0) > 0 AS night_user
FROM assignment a LEFT JOIN d USING (customer_id)""").df()
u["change"] = u.day_post - u.day_pre

rows = []
for name, g in [("night users", u[u.night_user]), ("other users", u[~u.night_user])]:
    rows.append({"segment": name, "users": len(g), "day_orders_before": round(g.day_pre.mean(), 3),
                 "day_orders_after": round(g.day_post.mean(), 3), "change": round(g.change.mean(), 3)})
show("B1a day orders per user, 8 weeks before and after launch", pd.DataFrame(rows))

a, b = u[u.night_user].change, u[~u.night_user].change
diff = a.mean() - b.mean()
se = np.sqrt(a.var() / len(a) + b.var() / len(b))
show("B1b difference in change (night users minus other users)",
     f"{diff:.3f} day orders per user, 95% CI {diff - 1.96 * se:.3f} to {diff + 1.96 * se:.3f}, p = {2 * stats.norm.sf(abs(diff / se)):.3g}")

c, f = u[u.grp == "control"].day_post, u[u.grp == "free_delivery"].day_post
d2 = f.mean() - c.mean(); se2 = np.sqrt(c.var() / len(c) + f.var() / len(f))
show("B1c randomised check: day orders per user after launch, free delivery minus control",
     f"{d2:.3f}, 95% CI {d2 - 1.96 * se2:.3f} to {d2 + 1.96 * se2:.3f}, p = {2 * stats.norm.sf(abs(d2 / se2)):.3g}")

# ---------- Bonus 2: four-week night demand forecast ----------
wk = con.execute("""
SELECT city, date_diff('day', DATE '2026-08-03', order_date) // 7 + 1 AS week, count(*) AS n
FROM orders WHERE since_launch AND period = 'night' GROUP BY ALL""").df()
total = wk.groupby("week", as_index=False).n.sum().assign(city="All cities")
wk = pd.concat([wk, total])
future = pd.DataFrame({"week": [17, 18, 19, 20]})
out = []
for city, g in wk.groupby("city"):
    fit = g[g.week >= 11]  # after the novelty fade
    m = sm.OLS(fit.n, sm.add_constant(fit.week.astype(float))).fit()
    pred = m.get_prediction(sm.add_constant(future.week.astype(float), has_constant="add")).summary_frame(alpha=0.2)
    for w, mean, lo, hi in zip(future.week, pred["mean"], pred.obs_ci_lower, pred.obs_ci_upper):
        out.append({"city": city, "week": w, "starts": str((pd.Timestamp("2026-08-03") + pd.Timedelta(weeks=int(w) - 1)).date()),
                    "forecast": round(mean), "low_80": round(lo), "high_80": round(hi),
                    "last_4_week_avg": round(g[g.week >= 13].n.mean())})
fc = pd.DataFrame(out)
show("B2a weekly night orders, history", wk.pivot(index="week", columns="city", values="n").reset_index())
show("B2b forecast of night orders for the next 4 weeks (80% prediction interval)", fc)
show("B2c four-week totals", fc.groupby("city", as_index=False).forecast.sum().rename(columns={"forecast": "four_week_total"}))
