from pathlib import Path
import pandas as pd

for f in sorted(Path("data").rglob("*")):
    if not f.is_file():
        continue
    print("\n=====", f)
    ext = f.suffix.lower()
    if ext == ".csv":
        df = pd.read_csv(f, dtype=str)
        print("rows:", len(df))
        print(df.head(3).T.to_string())
        blanks = df.isna().sum()
        print("blanks:", blanks[blanks > 0].to_dict())
    elif ext in (".md", ".txt", ".json"):
        print(f.read_text(encoding="utf-8", errors="replace"))