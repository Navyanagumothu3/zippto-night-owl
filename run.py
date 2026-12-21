import duckdb

con = duckdb.connect("data/zippto.duckdb")
for path in ["clean.sql", "questions.sql"]:
    for block in open(path, encoding="utf-8").read().split(";"):
        lines = block.strip().splitlines()
        title = lines[0].lstrip("- ")
        result = con.execute(block)
        if path == "questions.sql":
            print("\n==", title)
            print(result.df().to_string(index=False))
con.close()
