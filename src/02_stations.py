"""Build the station -> jurisdiction lookup from Capital Bikeshare's public GBFS feed.

Output: data/ref/stations.csv with short_name (matches trip start_station_id),
name, lat, lon, region name and a jurisdiction group (DC, MD, VA).
"""
from pathlib import Path

import pandas as pd
import requests

GBFS = "https://gbfs.lyft.com/gbfs/2.3/dca-cabi/en/{feed}.json"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "ref"

JURISDICTION = {
    "Washington, DC": "DC",
    "Montgomery County, MD (North)": "MD",
    "Montgomery County, MD (South)": "MD",
    "Prince George's County": "MD",
    "Alexandria, VA": "VA",
    "Arlington, VA": "VA",
    "Fairfax, VA": "VA",
    "Falls Church, VA": "VA",
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    regions = requests.get(GBFS.format(feed="system_regions"), timeout=60).json()["data"]["regions"]
    stations = requests.get(GBFS.format(feed="station_information"), timeout=60).json()["data"]["stations"]
    region_name = {r["region_id"]: r["name"] for r in regions}

    df = pd.DataFrame(
        {
            "short_name": s.get("short_name"),
            "name": s.get("name"),
            "lat": s.get("lat"),
            "lon": s.get("lon"),
            "region": region_name.get(s.get("region_id"), "Unknown"),
        }
        for s in stations
    )
    df["jurisdiction"] = df["region"].map(JURISDICTION)
    # Some newer stations have no region_id in the feed: borrow the jurisdiction
    # of the nearest station that has one.
    df["jurisdiction_source"] = "gbfs_region"
    known = df[df["jurisdiction"].notna()]
    unknown = df["jurisdiction"].isna()
    for i, row in df[unknown].iterrows():
        d2 = (known["lat"] - row["lat"]) ** 2 + (known["lon"] - row["lon"]) ** 2
        df.at[i, "jurisdiction"] = known.loc[d2.idxmin(), "jurisdiction"]
        df.at[i, "jurisdiction_source"] = "nearest_station"
    print(f"{unknown.sum()} stations had no region and were filled from the nearest station")
    df.to_csv(OUT / "stations.csv", index=False)
    print(df["jurisdiction"].value_counts(dropna=False).to_string())


if __name__ == "__main__":
    main()
