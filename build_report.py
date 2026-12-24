"""Builds report.pdf. Usage: python build_report.py [dashboard_url]"""
import sys, textwrap
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
                                XPreformatted, KeepTogether)

DASH = sys.argv[1] if len(sys.argv) > 1 else "(add dashboard link here)"
REPO = "https://github.com/Navyanagumothu3/zippto-night-owl"
ss = getSampleStyleSheet()
B = ParagraphStyle("B", parent=ss["Normal"], fontName="Helvetica", fontSize=9.2, leading=12.4, spaceAfter=4)
SM = ParagraphStyle("SM", parent=B, fontSize=7.8, leading=9.8, spaceAfter=0)
H1 = ParagraphStyle("H1", parent=B, fontName="Helvetica-Bold", fontSize=14, leading=17, spaceBefore=8, spaceAfter=5, textColor=colors.HexColor("#2B2470"))
H2 = ParagraphStyle("H2", parent=B, fontName="Helvetica-Bold", fontSize=10.5, leading=13, spaceBefore=6, spaceAfter=3)
TT = ParagraphStyle("TT", parent=H1, fontSize=20, leading=24, spaceBefore=0)
CODE = ParagraphStyle("CODE", fontName="Courier", fontSize=6, leading=7.1)

def P(t, s=B): return Paragraph(t, s)
def bullets(items): return [Paragraph(t, B, bulletText="-") for t in items]

def table(rows, widths, head=True, font=SM):
    data = [[Paragraph(str(c), font) for c in r] for r in rows]
    t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1 if head else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B9B6D6")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
    if head: style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8E6F7")))
    t.setStyle(TableStyle(style))
    return t

def head(t): return f"<b>{t}</b>"
s = []

# ---------------- Summary ----------------
s += [P("Zippto Night Owl: are late-night orders making or losing money?", TT),
      P("Round 2 report, Data Analyst (Gen AI). Navya Nagumothu, December 2026. "
        f"Code: {REPO}. Dashboard: {DASH}.", SM), Spacer(1, 6),
      P("Summary and decision", H1),
      P("<b>The CFO is right on the numbers, and Growth is right that free delivery raises orders, but the extra orders do not pay for themselves.</b> "
        "Night orders lose Rs 21.52 each (day orders earn Rs 97.17), about Rs 6.3 lakh over the 8 weeks since launch. "
        "Before the fixed night store cost a night order earns about Rs 48.71, so each night store would need about 47 orders a night to break even. "
        "It gets about 33. Free delivery lifted night orders per user by 14.9%, but the lift faded from +37% in week 1 to 0% in week 8, "
        "daytime orders did not move, and night margin per user fell 31%."),
      P("<b>Decision:</b> stop free night delivery now; close nights in Gurugram and Hyderabad; keep Bengaluru and Mumbai nights on a four-week trial with the delivery fee charged. "
        "Projected result: about +Rs 0.64 lakh over 8 weeks against -Rs 6.3 lakh today (section 6)."),
      P("Contents: 1 data quality, 2 unit economics, 3 the 12 answers, 4 experiment, 5 dashboard, 6 CFO memo, 7 AI judgment, 8 bonus analyses, appendix with all SQL.", SM)]

# ---------------- M1 ----------------
s += [P("1. Data quality (M1)", H1),
      P("The raw orders file has 340,249 rows. Every issue below was found with queries in audit.py and audit2.py and fixed in clean.sql. "
        "The numbers in brackets are rows affected in the raw file.")]
s.append(table([
    [head("Issue"), head("Rows affected"), head("What I found"), head("Fix")],
    ["Duplicate rows", "3,702 (3,579 order rows, 123 refund rows)",
     "Same order_id appears more than once. 1,497 of the repeated orders appear once in each source system (UTC and IST); the rest differ only in city spelling or are exact copies (1,133 exact copies in the file).",
     "Keep one row per order_id. 340,249 rows become 336,547."],
    ["Mixed UTC and IST", "102,224 (all legacy_pos rows, timestamps ending in Z)",
     "legacy_pos is UTC, app is IST. This matters for the 00:00 to 04:00 window: 20:00Z is 01:30 IST, a night order.",
     "Add 5h30m to UTC rows. After the fix, all 3,579 repeated orders have identical times, which confirms the conversion."],
    ["City spellings", "102,359 rows not in the standard spelling",
     "13 spellings for 4 cities (BLR, Bangalore, bengaluru with trailing space, Bombay, Gurgaon, Hyd, and so on).",
     "Map to Bengaluru, Mumbai, Gurugram, Hyderabad. Orders now match their store's city (0 mismatches)."],
    ["Test orders", "917 raw rows (900 after duplicates removed)",
     "One customer who is not in the customer list, GMV of Rs 1 on every row. 171 of these have a discount larger than the order.",
     "Remove rows where is_test is true."],
    ["Refunds as negative rows", "10,128 raw rows (10,005 after duplicates)",
     "Refund rows have order_id with a -R suffix (my first audit missed this, see section 7). Some carry the refund time, not the order time.",
     "Strip -R to link to the parent order; count the refund in the parent order's night or day. All 10,005 match a delivered order."],
    ["Cancelled orders", "8,661",
     "Not delivered, so out of scope for the questions.", "Keep only status DELIVERED."]],
    [28, 33, 70, 49]))
s += [Spacer(1, 4),
      P("<b>Row bridge:</b> 340,249 raw - 3,702 duplicates = 336,547 - 10,005 refund rows = 326,542 - 900 test = 325,642 - 8,661 cancelled = <b>316,981 delivered orders</b>. "
        "Integrity checks that must return zero all do: refunds without a delivered order, city mismatches against the store, and night orders from stores without night delivery.")]

# ---------------- M2 ----------------
s += [P("2. Unit economics (M2)", H1),
      P("Definitions (from cost_sheet.json). Net revenue = 22% of (GMV - discount) + delivery fee. Margin = net revenue - rider cost (by hour of order) - Rs 7 packaging "
        "- night store cost. Night store cost is Rs 2,300 for each of the 16 night-enabled stores for each of the 56 nights since launch "
        "(Rs 20.6 lakh in total), including store-nights with no orders. Orders since launch: 29,343 night, 144,383 day. Refunds are not in the cost sheet formula, "
        "so the headline margin excludes them; a stricter version is given below.")]
s.append(KeepTogether(table([
    [head("Per order, since launch (Rs)"), head("Orders"), head("GMV"), head("Discount"), head("Net revenue"), head("Rider"), head("Packaging"), head("Store"), head("Margin")],
    ["Night 00-04", "29,343", "475.1", "10.8", "113.7", "58.0", "7.0", "70.2", "<b>-21.52</b>"],
    ["Morning 06-12", "30,545", "573.5", "11.6", "138.6", "34.0", "7.0", "0", "97.61"],
    ["Afternoon 12-17", "39,435", "579.4", "11.7", "139.9", "34.0", "7.0", "0", "98.88"],
    ["Evening 17-24", "74,403", "573.9", "11.8", "138.7", "35.6", "7.0", "0", "96.09"],
    ["All day orders", "144,383", "575.3", "-", "-", "-", "-", "0", "<b>97.17</b>"]],
    [33, 16, 15, 19, 21, 14, 18, 14, 20])))
s += [Spacer(1, 4),
      P("<b>Are night orders margin-positive? Not once the store cost is included.</b> Before the store cost the margin is +Rs 48.71 per night order, the same in every night hour "
        "(Rs 48.2 to 49.2). The rider costs Rs 58 at night against Rs 34 to 36 by day, and night order value is lower (Rs 475 against Rs 575). "
        "The fixed store cost then adds Rs 70.2 per order. Breaking even needs 2,300 / 48.71 = about 47 orders per store-night; the actual average is 29,343 / 896 = 32.7. "
        "Subtracting refunds as well (night refund rate 2.7% against 1.8% by day) the margin is -Rs 34.44 at night and Rs 86.76 by day.")]
s.append(table([
    [head("Night, by city"), head("Night orders"), head("Orders per store-night"), head("Margin before store (Rs)"), head("Store cost per order (Rs)"), head("Margin per order (Rs)")],
    ["Bengaluru", "10,070", "45.0", "49.39", "51.2", "<b>-1.77</b>"],
    ["Mumbai", "8,973", "40.1", "48.01", "57.4", "<b>-9.41</b>"],
    ["Gurugram", "5,239", "23.4", "47.69", "98.3", "<b>-50.65</b>"],
    ["Hyderabad", "5,061", "22.6", "49.66", "101.8", "<b>-52.14</b>"]],
    [28, 22, 30, 32, 32, 26]))
s += [P("Only 1 of the 16 night stores (SBEN01) made money over the period. The 8 Gurugram and Hyderabad stores each lost about Rs 63,000 to Rs 68,000. "
        "Margin by hour band and city is in the dashboard and in experiment.txt (section 5 of its output).", SM)]

# ---------------- M3 ----------------
s += [P("3. The 12 questions (M3)", H1),
      P("Answers use cleaned, delivered orders. Night is 00:00 to 04:00 IST; since launch is on or after 28 September 2026 00:00 IST. "
        "Each query is in questions.sql (full text in the appendix); the label Q1 to Q12 matches.")]
s.append(table([
    [head("#"), head("Question"), head("Answer"), head("Query")],
    ["1", "Delivered orders after cleaning (16 weeks)", "<b>316,981</b>", "Q1 in questions.sql"],
    ["2", "Net GMV by city since launch, ranked", "1. Bengaluru Rs 3,21,23,772<br/>2. Mumbai Rs 2,91,64,027<br/>3. Gurugram Rs 1,70,17,373<br/>4. Hyderabad Rs 1,68,15,853", "Q2"],
    ["3", "Night share of orders since launch", "<b>16.89%</b>", "Q3"],
    ["4", "Average order value, night and day", "Night <b>Rs 475.08</b>, day <b>Rs 575.30</b>", "Q4"],
    ["5", "On-time %, night and day", "Night <b>80.31%</b>, day <b>66.58%</b>", "Q5"],
    ["6", "Contribution margin per order, night and day", "Night <b>-Rs 21.52</b>, day <b>Rs 97.17</b> (after refunds: -34.44 and 86.76)", "Q6"],
    ["7", "City with the most negative night margin per order", "<b>Hyderabad</b>, -Rs 52.14 (Gurugram -50.65, Mumbai -9.41, Bengaluru -1.77)", "Q7"],
    ["8", "Night repeat rate (2 or more night orders)", "<b>85.72%</b>", "Q8"],
    ["9", "Refund rate (refunded GMV as % of GMV)", "Night <b>2.719%</b>, day <b>1.810%</b>", "Q9"],
    ["10", "Duplicate order rows removed", "<b>3,702</b> (3,579 order rows plus 123 duplicate refund rows)", "Q10"],
    ["11", "Raw rows with UTC timestamps", "<b>102,224</b>", "Q11"],
    ["12", "Night orders per assigned user, and lift", "Control <b>0.6501</b> (13,589 orders, 20,902 users); free delivery <b>0.7467</b> (15,754 orders, 21,098 users); lift <b>+14.85%</b>", "Q12"]],
    [8, 58, 85, 29]))

# ---------------- M4 ----------------
s += [P("4. Experiment readout (M4)", H1),
      P("Unit of analysis: the assigned user (42,000 users, all assigned on 28 September), including users who never ordered at night. "
        "Free delivery group: 21,098 users; control: 20,902. Intervals are 95%. Per-order metrics use user-level variance because users, not orders, were randomised."),
      P("Randomisation check", H2),
      *bullets(["Group sizes are consistent with 50/50 (p = 0.34) and the city mix is balanced (p = 0.49).",
                "Pre-launch orders per user (3.41 and 3.41) and GMV per user (Rs 1,973 and Rs 1,962) are balanced.",
                "Two small imbalances: 86.8% of the free group had ordered before launch against 85.8% (p = 0.002), and the free group signed up about 3 days later on average (p = 0.009). "
                "With 42,000 users small gaps become significant. I re-estimated the effects controlling for city, pre-launch orders, pre-launch activity and signup date: "
                "night orders +0.097 per user (raw +0.097), night margin -Rs 12.49 per user (raw -12.48). The imbalance does not explain the result.",
                "Manipulation check: the free group paid Rs 0 night delivery on 100% of night orders; control paid Rs 25."]),
      P("Effects since launch (free delivery minus control)", H2)]
s.append(table([
    [head("Metric"), head("Control"), head("Free"), head("Difference (95% CI)"), head("Lift"), head("p")],
    ["Night conversion (share of users with a night order)", "21.18%", "21.53%", "+0.35 pts (-0.43 to +1.14)", "+1.7%", "0.38"],
    ["Night orders per user", "0.6501", "0.7467", "+0.0966 (+0.0670 to +0.1262)", "+14.85%", "<0.001"],
    ["Night AOV (Rs)", "474.5", "475.5", "+1.0 (-4.2 to +6.2)", "+0.2%", "0.71"],
    ["Night margin per order, before store cost (Rs)", "61.99", "37.26", "-24.73 (-25.87 to -23.59)", "-39.9%", "<0.001"],
    ["Night margin per user, before store cost (Rs)", "40.30", "27.82", "-12.48 (-14.16 to -10.80)", "-31.0%", "<0.001"],
    ["Day orders per user", "3.421", "3.454", "+0.033 (-0.026 to +0.091)", "+0.9%", "0.28"],
    ["Total margin per user, night and day (Rs)", "371.84", "364.37", "-7.47 (-13.77 to -1.16)", "-2.0%", "0.02"]],
    [58, 17, 17, 50, 14, 14]))
s += [Spacer(1, 4),
      P("The store cost is fixed and shared by both groups, so margin is compared before it. Free delivery gave up the Rs 25 fee on every order and the extra 0.097 orders per user "
        "did not make up for it. Order value did not change and daytime orders did not change, so there is no sign that free night delivery builds a wider habit."),
      P("Novelty effect", H2)]
s.append(table([
    [head("Week since launch"), "1", "2", "3", "4", "5", "6", "7", "8"],
    [head("Lift in night orders per user"), "+36.6%", "+27.2%", "+12.1%", "+14.4%", "+10.2%", "+12.5%", "+7.5%", "0.0%"],
    [head("p-value"), "<0.001", "<0.001", "0.002", "<0.001", "0.011", "0.002", "0.062", "0.99"]],
    [48, 17, 17, 17, 17, 17, 17, 17, 17]))
s += [Spacer(1, 4),
      P("The gap between groups was 0.072 orders per user in weeks 1 to 4 and 0.024 in weeks 5 to 8; the difference between those (-0.048, CI -0.064 to -0.032, p < 0.001) shows the lift is shrinking. "
        "The control group is flat at about 0.08 orders per user per week, so the fall comes from the free group coming down to the control level. This looks like a novelty effect."),
      P("Could the result be wrong?", H2),
      *bullets(["Eight weeks is short. The lift is close to zero by week 8, but it could move again; I cannot see beyond the data.",
                "Only one price was tested (Rs 0 against Rs 25), so I cannot say what a Rs 10 fee would do.",
                "I looked at seven metrics plus eight weekly rows. The headline results are far below p = 0.001, but the conversion, AOV and day-order results are not significant and I do not claim effects there.",
                "Margin uses the cost sheet as given (rider cost by hour, flat packaging), and excludes refunds.",
                "Closing a night store might also reduce day orders from its customers. This data cannot test that."])]

# ---------------- M5 ----------------
s += [P("5. Dashboard (M5)", H1),
      P(f"Live link: {DASH}. Built in Streamlit from dashboard_orders.parquet (delivered orders, customer ids replaced by numbers). "
        "It shows orders, GMV, AOV, margin per order, repeat rate and on-time %, filtered by city, hour band, week and experiment group. "
        "Drill-down goes city, then store, then day. The night store cost is shared over each store-week's night orders, so margin per order is correct under every filter. "
        "With the default filter (weeks 9 to 16) the dashboard shows night margin -21.52 and day 97.17, matching Q6.")]

# ---------------- M6 CFO memo (one page) ----------------
s.append(PageBreak())
s += [P("6. CFO memo (M6)", H1),
      P("<b>To:</b> CFO &nbsp;&nbsp; <b>From:</b> Navya Nagumothu, Data Analyst &nbsp;&nbsp; <b>Re:</b> Midnight-to-4 AM delivery, first 8 weeks", B),
      P("Decision", H2),
      P("<b>End free night delivery now. Close night delivery in Gurugram and Hyderabad. Keep Bengaluru and Mumbai nights for a four-week trial with the Rs 25 fee, "
        "and keep a store only if it averages 37 or more orders a night.</b> "
        "Projected over 8 weeks: Bengaluru +Rs 0.73 lakh, Mumbai -Rs 0.09 lakh, against -Rs 6.3 lakh across all four cities today."),
      P("Three pieces of evidence", H2),
      P("<b>1. Nights lose money because of the fixed store cost, not the orders.</b> A night order earns Rs 48.71 before store cost, but each night store costs Rs 2,300 and averages only 33 orders a night. "
        "The result is -Rs 21.52 per order against +Rs 97.17 by day, about -Rs 6.3 lakh in total. Breakeven is about 47 orders per store-night. Bengaluru (45) and Mumbai (40) are close; "
        "Gurugram (23) and Hyderabad (23) are far away, and 8 of the 16 stores sit there.", B),
      P("<b>2. Free delivery buys orders at a loss.</b> In the randomised test it raised night orders per user by 14.9% (95% CI roughly 10% to 19%), but cut night margin per user by 31% "
        "and total margin per user by 2% (p = 0.02). Order value and daytime orders did not change.", B),
      P("<b>3. The lift is a novelty effect, not a habit.</b> The lift was +37% in week 1, +12% by week 4 and 0% in week 8 (weeks 1 to 4 against 5 to 8: p < 0.001). "
        "Growth's habit argument is not supported: free-delivery users did not order more by day either. "
        "Night customers who do order are loyal (85.7% order twice or more), and they are on time more often (80% against 67%), which is a reason to keep the best stores, not all of them.", B),
      P("Projection by city, 8 weeks (control-group behaviour scaled to all users)", H2)]
s.append(table([
    [head("City"), head("Today (Rs)"), head("Orders per store-night with fee"), head("With fee, no free delivery (Rs)")],
    ["Bengaluru", "-17,816", "42.4", "+72,585"],
    ["Mumbai", "-84,422", "36.5", "-9,080"],
    ["Gurugram", "-265,380", "21.4", "-222,490"],
    ["Hyderabad", "-263,896", "21.6", "-209,280"],
    ["Bengaluru + Mumbai only", "-102,238", "-", "<b>+63,505</b>"]],
    [48, 30, 50, 46]))
s += [Spacer(1, 3), P("Risks", H2),
      *bullets(["The projection assumes that when the fee is charged, everyone behaves like today's control group, and that costs do not change. Only Rs 0 and Rs 25 were tested.",
                "Eight weeks of data. The novelty fade is clear, but I cannot see a longer-run habit.",
                "Closing Gurugram and Hyderabad nights could cost some daytime orders. Night customers did not order more by day after launch (section 8), so a large halo is unlikely, but the effect of closing a store is untested; measure it on the closed stores.",
                "Mumbai is at breakeven (36.5 orders against about 37 needed). A small drop in demand makes it a loss, so the trial needs a stop rule.",
                "Refunds are higher at night (2.7% against 1.8%). The cost sheet ignores refunds; counting them makes night about Rs 13 per order worse."])]

# ---------------- M7 ----------------
s.append(PageBreak())
s += [P("7. AI judgment (M7)", H1),
      P("<b>Where AI helped.</b> I worked with Claude throughout, as one works with a pair-programmer. It drafted the SQL and Python for the audit, the cleaning pipeline, "
        "the twelve answers, the experiment tests and the dashboard, and it explained each step so that I could run it, read it and question it. Its greatest value was speed on repetitive code, "
        "and an early warning about the traps hidden in the brief: UTC against IST at the midnight boundary, store-nights with no orders, and the need to treat users, not orders, as the unit of the experiment."),
      P("<b>How I checked it.</b> I ran every script myself on the full dataset and compared each output with independent checks instead of trusting the code on its face:"),
      *bullets(["The row bridge reconciles exactly, from 340,249 raw rows to 316,981 delivered orders, and the three integrity checks (refunds without an order, city mismatches, night orders at day-only stores) all return zero.",
                "Night orders since launch come to 29,343 in the margin query and to 13,589 + 15,754 in the experiment query, two separate calculations that agree.",
                "After the UTC correction every duplicated order carries an identical timestamp, which could not happen with a wrong offset.",
                "The dashboard, which computes margin independently of the SQL, reproduces the Q6 figures (-21.52 and 97.17).",
                "The regression-adjusted experiment estimates agree with the raw differences, so the small pre-launch imbalance does not drive the result."]),
      P("<b>Where AI was wrong.</b> The first audit assumed that a refund row shares the order_id of the order it refunds, so it reported that none of the 10,128 refunds matched an order. "
        "Reading sample rows showed that refund ids carry a -R suffix. Left uncorrected, this would have omitted every refund from net GMV and the refund rate. I corrected the join in clean.sql, "
        "and the final check confirms that all 10,005 distinct refunds now match a delivered order. A second, smaller slip: the experiment table printed a lift of -898% for the change between "
        "weeks 1-4 and weeks 5-8. A percentage of a number close to zero is meaningless, so I suppressed it for that row."),
      P("<b>What I would not delegate.</b> The decision itself. The model can compute a margin, but whether to close a city depends on judgment about risk, which is why the memo states its assumptions and the evidence that would change the recommendation.", B),
      P("Every number in this report comes from the queries in the repository and can be reproduced by running run.py and experiment.py on the dataset.", SM)]

# ---------------- Bonus ----------------
s += [P("8. Bonus analyses", H1),
      P("Do night users also order more during the day?", H2),
      P("The 8,968 users who ordered at night after launch placed 3.454 day orders in the eight weeks before launch and 3.439 in the eight weeks after (a change of -0.015). "
        "Everyone else went from 3.399 to 3.437 (+0.038). The difference in change is -0.053 day orders per user (95% CI -0.114 to +0.008, p = 0.09). "
        "There is no evidence of a daytime halo; if anything the shift is slightly the other way, and not significant. "
        "The randomised test says the same: free delivery raised night orders by 15%, yet day orders per user rose by only 0.033 (CI -0.026 to +0.091, p = 0.28), so the extra night orders did not bring extra day orders. "
        "The first comparison is observational, because night users choose themselves; the second is causal, but only for free delivery."),
      P("Four-week night demand forecast", H2),
      P("Method: a straight-line trend per city fitted to weekly night orders in weeks 11 to 16, after the novelty fade, with 80% prediction intervals. "
        "It assumes the current policy continues. By week 8 the two experiment groups ordered at the same rate, so this is close to what a fee-for-all policy would give.")]
s.append(table([
    [head("Night orders"), head("Week 17 (23 Nov)"), head("Week 18"), head("Week 19"), head("Week 20 (14 Dec)"), head("4-week total"), head("Last 4 weeks, per week")],
    ["All cities", "3,491", "3,458", "3,425", "3,393", "<b>13,767</b>", "3,570"],
    ["Bengaluru", "1,168", "1,151", "1,133", "1,115", "4,567", "1,211"],
    ["Mumbai", "1,111", "1,113", "1,115", "1,117", "4,456", "1,104"],
    ["Gurugram", "622", "613", "605", "596", "2,436", "642"],
    ["Hyderabad", "590", "581", "573", "564", "2,308", "613"]],
    [28, 26, 20, 20, 26, 24, 26]))
s += [Spacer(1, 4),
      P("The total drifts from about 3,490 to 3,390 orders a week, below the recent 3,570, because Bengaluru, Gurugram and Hyderabad are falling by about 1.5% a week while Mumbai is flat. "
        "The 80% range for all cities is 3,311 to 3,670 in week 17 and 3,144 to 3,641 in week 20. Limits: only six weekly points per city, so the intervals are approximate; no holiday seasonality can be estimated; "
        "and the data ends on 22 November, so these weeks cannot be checked against actuals here.")]

# ---------------- Appendix ----------------
s.append(PageBreak())
s.append(P("Appendix: SQL", H1))
for path in ["clean.sql", "questions.sql"]:
    s.append(P(path, H2))
    lines = []
    for line in open(path, encoding="utf-8").read().splitlines():
        indent = len(line) - len(line.lstrip())
        lines += textwrap.wrap(line, 150, subsequent_indent=" " * (indent + 4)) or [""]
    s.append(XPreformatted(escape("\n".join(lines)), CODE))

def footer(c, d):
    c.saveState(); c.setFont("Helvetica", 7.5); c.setFillColor(colors.grey)
    c.drawString(18 * mm, 10 * mm, "Zippto Night Owl report - Navya Nagumothu"); c.drawRightString(192 * mm, 10 * mm, f"Page {d.page}")
    c.restoreState()

SimpleDocTemplate("report.pdf", pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm, bottomMargin=16 * mm,
                  title="Zippto Night Owl report", author="Navya Nagumothu").build(s, onFirstPage=footer, onLaterPages=footer)
print("report.pdf written")
