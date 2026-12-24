# Zippto Night Owl: are late-night orders making or losing money?

Round 2 project, Data Analyst (Gen AI). Solo build by Navya Nagumothu.

- **Report (includes the 1-page CFO memo):** [report.pdf](report.pdf)
- **Live dashboard:** https://zippto-night-owl-9oygh3hivxku9bs7tcyimy.streamlit.app/

## Answer in short

Night orders lose Rs 21.52 each (day orders earn Rs 97.17) because every night store costs Rs 2,300 a night and averages about 33 orders against about 47 needed to break even. Free night delivery raised night orders per user by 14.9%, but the lift faded to 0% by week 8, daytime orders did not move, and margin per user fell. Recommendation: end free night delivery, close nights in Gurugram and Hyderabad, trial Bengaluru and Mumbai with the fee.

## Files

| File | What it does |
|---|---|
| `inspect_data.py` | Prints the structure of each raw file |
| `audit.py`, `audit2.py` | Data quality audit: counts of every planted issue (outputs saved in `audit_output.txt`, `audit2_output.txt`) |
| `clean.sql` | Cleaning pipeline in DuckDB SQL: UTC to IST, city spellings, duplicates, test orders, refunds linked by the `-R` id, margin inputs |
| `questions.sql` | The 12 business questions and the row-count checks |
| `run.py` | Runs `clean.sql` and `questions.sql` (output saved in `answers.txt`) |
| `experiment.py` | Randomisation checks, effects with 95% intervals, novelty by week, adjusted estimates, margin by hour band and city, scenario by city (output in `experiment.txt`) |
| `bonus.py` | Bonus: do night users order more by day, and a 4-week night demand forecast (output in `bonus.txt`) |
| `export.py` | Writes `dashboard_orders.parquet` for the dashboard |
| `app.py` | Streamlit dashboard |
| `build_report.py` | Builds `report.pdf` |

## Reproduce

The raw dataset is not in this repo. Put the dataset files in `data/`, then:

```
pip install pandas duckdb openpyxl scipy statsmodels streamlit plotly pyarrow reportlab
python audit.py
python run.py
python experiment.py
python export.py
streamlit run app.py
python build_report.py "<dashboard url>"
```

## Key decisions

- Night is 00:00 to 03:59 IST. `legacy_pos` timestamps (ending in Z) are UTC and get +5:30 before the night flag is set.
- One row per `order_id` after standardising time and city. Refund rows (`-R` suffix) are linked to their parent order and counted in that order's night or day.
- Margin follows `cost_sheet.json`: 22% of (GMV - discount) + delivery fee, minus rider cost by hour, Rs 7 packaging and night store cost for every night-enabled store on every night since launch, including nights with no orders. Refunds are excluded from the headline margin, and a version with refunds is shown.
- The experiment is analysed per assigned user, including users with no night orders.
