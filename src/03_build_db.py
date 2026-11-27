"""Run the SQL models in sql/ against data/cabi.duckdb, in file-name order."""
import os
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    os.chdir(ROOT)  # SQL files use paths relative to the project root
    con = duckdb.connect("data/cabi.duckdb")
    for sql_file in sorted(Path("sql").glob("*.sql")):
        print(f"running {sql_file}")
        con.execute(sql_file.read_text())
    for table in ["dim_station", "stg_trips", "fct_trips", "fct_daily", "fct_station_month"]:
        n = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        print(f"{table:20s} {n:>12,} rows")
    con.execute("CHECKPOINT")
    con.close()


if __name__ == "__main__":
    main()
