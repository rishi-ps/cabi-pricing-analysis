"""Download Capital Bikeshare monthly trip files and convert them to slim Parquet.

Each month's zip is downloaded, read with DuckDB, written to data/raw/trips_YYYYMM.parquet
(only the columns the analysis needs, zstd-compressed), and the zip is deleted.
Months already converted are skipped, so the script can be re-run safely.

Usage: python src/01_download.py [start YYYYMM] [end YYYYMM]
"""
import io
import sys
import tempfile
import zipfile
from pathlib import Path

import duckdb
import requests

BASE = "https://s3.amazonaws.com/capitalbikeshare-data/{ym}-capitalbikeshare-tripdata.zip"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw"


def months(start: str, end: str):
    y, m = int(start[:4]), int(start[4:])
    while f"{y}{m:02d}" <= end:
        yield f"{y}{m:02d}"
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def convert(ym: str) -> None:
    target = OUT / f"trips_{ym}.parquet"
    if target.exists():
        print(f"{ym}: already done")
        return
    resp = requests.get(BASE.format(ym=ym), timeout=300)
    resp.raise_for_status()
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            csvs = [n for n in zf.namelist() if n.endswith(".csv") and "__MACOSX" not in n]
            for n in csvs:
                zf.extract(n, tmp)
        files = [str(Path(tmp) / n) for n in csvs]
        con = duckdb.connect()
        con.execute(
            f"""
            COPY (
                SELECT
                    ride_id,
                    rideable_type,
                    CAST(started_at AS TIMESTAMP) AS started_at,
                    CAST(ended_at AS TIMESTAMP)   AS ended_at,
                    CAST(start_station_id AS VARCHAR) AS start_station_id,
                    CAST(end_station_id AS VARCHAR)   AS end_station_id,
                    CAST(start_lat AS DOUBLE) AS start_lat,
                    CAST(start_lng AS DOUBLE) AS start_lng,
                    member_casual
                FROM read_csv({files}, header = true, all_varchar = true)
            ) TO '{target}' (FORMAT parquet, COMPRESSION zstd)
            """
        )
        n = con.execute(f"SELECT count(*) FROM '{target}'").fetchone()[0]
    print(f"{ym}: {n:,} trips, {target.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    start = sys.argv[1] if len(sys.argv) > 1 else "202401"
    end = sys.argv[2] if len(sys.argv) > 2 else "202512"
    OUT.mkdir(parents=True, exist_ok=True)
    for ym in months(start, end):
        convert(ym)
