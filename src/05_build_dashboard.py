"""Build the interactive dashboard (dashboard/cabi_pricing_dashboard.html).

Reads the result tables written by src/04_analysis.py, so every number on the page
comes from the analysis. Uses only the Python standard library.

    python src/05_build_dashboard.py
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
TAB, TBL = OUT / "tableau", OUT / "tables"
TEMPLATE = ROOT / "dashboard" / "template"
TARGET = ROOT / "dashboard" / "cabi_pricing_dashboard.html"

SEGMENTS = ["Member e-bike", "Casual e-bike", "Casual classic", "Member classic"]


def rows(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def r(x, d=2):
    return round(float(x), d)


def main() -> None:
    data: dict = {}

    # Prices: average fee per ride under the old and new schedules
    data["prices"] = [
        {"segment": p[""], "old": r(p["avg_fee_old"]), "new": r(p["avg_fee_new"]), "change": r(p["price_change_pct"], 0),
         "minutes": r(p["avg_minutes"], 1)}
        for p in rows(TBL / "price_changes.csv")
    ]

    # Ride effects vs. member classic (main 2025-only estimate)
    data["effects"] = [
        {"area": e["area"], "segment": e["segment"], "window": e["window"], "est": r(e["effect_pct"], 1),
         "lo": r(e["ci_low_pct"], 1), "hi": r(e["ci_high_pct"], 1), "p": r(e["p_value"], 3)}
        for e in rows(TAB / "price_effects.csv")
    ]

    # Revenue by jurisdiction and segment, actual vs. old prices
    rev = rows(TAB / "revenue_by_jurisdiction.csv")
    data["revenue"] = [
        {"area": x["jurisdiction"], "segment": x["segment"], "trips": int(float(x["trips"])),
         "cf_trips": r(x["counterfactual_trips"], 0), "revenue": r(x["revenue"], 0), "cf_revenue": r(x["counterfactual_revenue"], 0)}
        for x in rev
    ]
    tot = next(x for x in rows(TAB / "revenue_impact.csv") if x["segment"] == "Total")
    data["total"] = {"revenue": r(tot["revenue"], 0), "cf_revenue": r(tot["counterfactual_revenue"], 0),
                     "revenue_change_pct": r(tot["revenue_change_pct"], 1), "ride_change_pct": r(tot["ride_change_pct"], 1),
                     "trips": int(float(tot["trips"])), "cf_trips": r(tot["counterfactual_trips"], 0)}

    # Daily rides, Jul 1 - Sep 3, 2025, by area group and segment
    daily = defaultdict(int)
    for x in rows(TAB / "daily_segments.csv"):
        if not ("2025-07-01" <= x["ride_date"] <= "2025-09-03"):
            continue
        seg = f'{x["rider_type"]} {"e-bike" if x["bike_type"] == "E-bike" else "classic"}'
        for area in (x["jurisdiction"], "MD + VA" if x["jurisdiction"] in ("MD", "VA") else None):
            if area:
                daily[(area, seg, x["ride_date"])] += int(float(x["trips"]))
    dates = sorted({k[2] for k in daily})
    data["daily"] = {
        "dates": dates,
        "series": {f"{a}|{s}": [daily.get((a, s, d), 0) for d in dates]
                   for a in ("DC", "MD + VA", "MD", "VA") for s in SEGMENTS},
    }

    # What-if scenarios for e-bike per-minute rates
    sc = defaultdict(list)
    elast = {}
    for x in rows(TAB / "price_scenarios.csv"):
        key = f'{x["elasticity_version"]}|{x["area"]}|{x["segment"]}'
        sc[key].append({"rate": r(x["per_minute_rate"]), "trips": r(x["projected_trips"], 0),
                        "revenue": r(x["projected_revenue"], 0), "label": x["rate_label"]})
        elast[key] = r(x["elasticity"])
    data["scenarios"] = sc
    data["elasticity"] = elast

    data["ride_length"] = {x["bike_type"]: {"pre": r(x["pre"], 1), "post": r(x["post"], 1)} for x in rows(TBL / "ride_length.csv")}
    data["surge"] = [
        {"comparison": x["comparison"], "segment": x["segment"], "est": r(x["effect_pct"], 1), "lo": r(x["ci_low_pct"], 1),
         "hi": r(x["ci_high_pct"], 1), "p": r(x["p_value"], 3)}
        for x in rows(TBL / "surge_effects.csv")
    ]

    page = (TEMPLATE / "page.html").read_text()
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    for marker, content in (("/*__CSS__*/", (TEMPLATE / "kit.css").read_text()),
                            ("/*__KIT__*/", (TEMPLATE / "kit.js").read_text()),
                            ("/*__DATA__*/", f"const DATA = {blob};"),
                            ("/*__PAGE__*/", (TEMPLATE / "page.js").read_text())):
        assert marker in page, marker
        page = page.replace(marker, content)
    TARGET.write_text(page)
    print(f"Wrote {TARGET.relative_to(ROOT)} ({TARGET.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
