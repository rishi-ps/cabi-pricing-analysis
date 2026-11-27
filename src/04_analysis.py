"""Estimate how the Aug 1, 2025 Capital Bikeshare price change affected ridership and revenue.

Design (see README for the full reasoning):
  * Comparison group: member classic rides. Their price did not change (still free for the
    first 45 minutes), they share the same streets, weather and day as the price-hit rides,
    so the daily log ratio  log(treated trips) - log(member classic trips)  cancels most
    shocks that hit everyone.
  * Seasonal control: the same calendar weeks in 2024, when prices did not change.
    The estimate is a difference-in-differences of that log ratio:
    (2025 post - 2025 pre) - (2024 post - 2024 pre), with day-of-week effects and
    Newey-West standard errors.
  * DC had a federal law-enforcement surge from about Aug 7 and a National Guard deployment
    from Aug 11, 2025. Maryland (and Virginia) stations had the same price change but no
    surge, so they give the clean price effect. The surge itself is estimated by comparing
    DC member classic rides (no price change) with suburban member classic rides.

Outputs: outputs/results.json, outputs/tables/*.csv, outputs/figures/*.png,
         outputs/tableau/*.csv
"""
import json
from datetime import date
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
FIG, TAB, TBL = OUT / "figures", OUT / "tableau", OUT / "tables"

PRICE_DATE = date(2025, 8, 1)
SURGE_DATE = date(2025, 8, 7)  # federal agents first; National Guard arrived Aug 11
PRE = ("07-04", "07-31")       # 4 weeks before the price change
POST = ("08-01", "08-28")      # 4 weeks after
POST_PRE_SURGE = ("08-01", "08-06")
SURGE_POST = ("08-07", "09-03")

SEGMENTS = {  # treated segment -> (rider_type, bike_type)
    "Member e-bike": ("Member", "E-bike"),
    "Casual e-bike": ("Casual", "E-bike"),
    "Casual classic": ("Casual", "Classic"),
}

# Chart styling: reference palette (dataviz skill), thin marks, recessive grid.
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 2,
    "font.size": 10, "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlecolor": INK,
    "axes.titlelocation": "left", "legend.frameon": False,
})


def load() -> pd.DataFrame:
    con = duckdb.connect(str(ROOT / "data" / "cabi.duckdb"), read_only=True)
    df = con.sql("SELECT * FROM fct_daily").df()
    con.close()
    df["ride_date"] = pd.to_datetime(df["ride_date"])
    df["mmdd"] = df["ride_date"].dt.strftime("%m-%d")
    return df


def in_window(s: pd.Series, w) -> pd.Series:
    return (s >= w[0]) & (s <= w[1])


def daily_series(df, jurisdictions, rider, bike) -> pd.Series:
    m = df["jurisdiction"].isin(jurisdictions) & (df["rider_type"] == rider) & (df["bike_type"] == bike)
    return df[m].groupby("ride_date")["trips"].sum()


def did(treated: pd.Series, control: pd.Series | None, pre, post) -> dict:
    """Difference-in-differences between the pre and post windows, 2025 vs 2024.

    Outcome is log(treated) - log(control) per day, or log(treated) when control is None
    (a "level" effect where only the same weeks of 2024 serve as the control).
    """
    d = pd.DataFrame({"t": treated, "c": control if control is not None else 1.0}).dropna()
    d = d[(d["t"] > 0) & (d["c"] > 0)].copy()
    d["y"] = np.log(d["t"]) - np.log(d["c"])
    mmdd = pd.Series(d.index.strftime("%m-%d"), index=d.index)
    d["post"] = in_window(mmdd, post).astype(int)
    keep = in_window(mmdd, pre) | (d["post"] == 1)
    d = d[keep & d.index.year.isin([2024, 2025])].copy()
    d["y2025"] = (d.index.year == 2025).astype(int)
    d["dow"] = d.index.day_of_week
    fit = smf.ols("y ~ y2025 * post + C(dow)", data=d).fit(cov_type="HAC", cov_kwds={"maxlags": 7})
    b, se = fit.params["y2025:post"], fit.bse["y2025:post"]
    return {
        "effect_pct": 100 * (np.exp(b) - 1),
        "ci_low_pct": 100 * (np.exp(b - 1.96 * se) - 1),
        "ci_high_pct": 100 * (np.exp(b + 1.96 * se) - 1),
        "p_value": float(fit.pvalues["y2025:post"]),
        "n_days": int(len(d)),
        "treated_trips_post_2025": int(d.loc[(d.y2025 == 1) & (d.post == 1), "t"].sum()),
    }


AREAS = {"MD": ["MD"], "VA": ["VA"], "MD + VA": ["MD", "VA"], "DC": ["DC"]}


def windows_for(area: str) -> dict:
    # In DC only the six days before the federal surge (Aug 7) are clean.
    if area == "DC":
        return {"Aug 1-6 (before surge)": POST_PRE_SURGE, "Aug 1-28 (includes surge)": POST}
    return {"Aug 1-28": POST}


def price_effects(df) -> pd.DataFrame:
    """Two measures per area and segment.

    relative: change vs. member classic rides on the same days (the CV's "vs. classic bikes").
              Overstates the loss of rides a little, because some e-bike riders switched to
              classic bikes and pushed the comparison group up.
    level:    change in the segment's own ride count vs. the same weeks of 2024. Used for revenue.
    """
    rows = []
    for area, js in AREAS.items():
        control = daily_series(df, js, "Member", "Classic")
        for wname, w in windows_for(area).items():
            for seg, (rider, bike) in SEGMENTS.items():
                treated = daily_series(df, js, rider, bike)
                rows.append({"area": area, "segment": seg, "post_window": wname, "measure": "relative",
                             **did(treated, control, PRE, w)})
            for seg, (rider, bike) in {**SEGMENTS, "Member classic": ("Member", "Classic")}.items():
                treated = daily_series(df, js, rider, bike)
                rows.append({"area": area, "segment": seg, "post_window": wname, "measure": "level",
                             **did(treated, None, PRE, w)})
    return pd.DataFrame(rows)


def surge_effects(df) -> pd.DataFrame:
    """Extra DC ride loss after the federal surge began, net of the price change.

    Baseline window is Aug 1-6: new prices already in force, no surge yet. Comparing that
    with Aug 7-Sep 3, DC vs. suburban stations, 2025 vs. 2024, cancels the price change
    (same prices in both windows), and riders switching from e-bikes to classic bikes is
    already under way in both windows. Suburban rides that end in DC are left out of the
    comparison group, since those riders were exposed to the surge too.
    """
    local = df[~df.ends_in_dc]
    rows = []
    for label, js in {"MD + VA": ["MD", "VA"], "MD": ["MD"]}.items():
        for seg, filt in [("All rides", None), ("Member classic", ("Member", "Classic"))]:
            if filt is None:
                dc = df[df.jurisdiction == "DC"].groupby("ride_date")["trips"].sum()
                sub = local[local.jurisdiction.isin(js)].groupby("ride_date")["trips"].sum()
            else:
                dc, sub = daily_series(df, ["DC"], *filt), daily_series(local, js, *filt)
            rows.append({"comparison": f"DC vs {label} (trips not ending in DC)", "segment": seg,
                         **did(dc, sub, POST_PRE_SURGE, SURGE_POST)})
    return pd.DataFrame(rows)


def rdit_effects(df) -> pd.DataFrame:
    """Main estimate: 2025 only, the 14 days before Aug 1 vs. the 14 days after
    (6 days in DC, to stop before the federal surge on Aug 7).

    Outcome is log(segment rides) - log(member classic rides) on the same day and in the same
    area, so weather and local events cancel; day-of-week effects are controlled. No 2024
    baseline is needed, which avoids the 2024 e-bike fleet growth and the Aug 2024 storm.
    """
    rows = []
    for area, js in AREAS.items():
        control = daily_series(df, js, "Member", "Classic")
        after_days = 5 if area == "DC" else 13
        lo, hi = pd.Timestamp("2025-07-18"), pd.Timestamp("2025-08-01") + pd.Timedelta(days=after_days)
        for seg, (rider, bike) in SEGMENTS.items():
            d = pd.DataFrame({"y": np.log(daily_series(df, js, rider, bike) / control)}).dropna()
            d = d[(d.index >= lo) & (d.index <= hi)].copy()
            d["post"] = (d.index >= pd.Timestamp(PRICE_DATE)).astype(int)
            d["dow"] = d.index.day_of_week
            fit = smf.ols("y ~ post + C(dow)", data=d).fit(cov_type="HAC", cov_kwds={"maxlags": 3})
            b_, se = fit.params["post"], fit.bse["post"]
            rows.append({"area": area, "segment": seg, "window": f"Jul 18-31 vs Aug 1-{1 + after_days}, 2025",
                         "effect_pct": 100 * (np.exp(b_) - 1), "ci_low_pct": 100 * (np.exp(b_ - 1.96 * se) - 1),
                         "ci_high_pct": 100 * (np.exp(b_ + 1.96 * se) - 1), "p_value": float(fit.pvalues["post"]),
                         "n_days": len(d)})
    return pd.DataFrame(rows)


def price_changes(df) -> pd.DataFrame:
    """Average ride fee per trip at old vs new prices, for the post-period trip mix."""
    m = (df.ride_date >= "2025-08-01") & (df.ride_date <= "2025-08-28")
    g = df[m].groupby(["rider_type", "bike_type"])[["trips", "est_revenue", "revenue_at_old_prices", "ride_minutes"]].sum()
    g["avg_fee_old"] = g["revenue_at_old_prices"] / g["trips"]
    g["avg_fee_new"] = g["est_revenue"] / g["trips"]
    g["avg_minutes"] = g["ride_minutes"] / g["trips"]
    g["price_change_pct"] = 100 * (g["avg_fee_new"] / g["avg_fee_old"] - 1)
    g.index = [f"{r} {b.lower()}" if b == "Classic" else f"{r} e-bike" for r, b in g.index]
    return g[["avg_minutes", "avg_fee_old", "avg_fee_new", "price_change_pct"]]


def effect_lookup(rd: pd.DataFrame) -> dict:
    """Ride effect to apply to each jurisdiction's trips, from the main (2025-only) estimate.

    The effect is relative to member classic rides, which are treated as unaffected. Since
    some e-bike riders switched to classic, this overstates lost rides a little, which makes
    the revenue gain conservative. DC uses its pre-surge estimate; MD and VA use the pooled
    suburban estimate (MD alone is small).
    """
    dc = rd[rd.area == "DC"].set_index("segment")["effect_pct"] / 100
    sub = rd[rd.area == "MD + VA"].set_index("segment")["effect_pct"] / 100
    dc["Member classic"] = sub["Member classic"] = 0.0
    return {"DC": dc, "MD": sub, "VA": sub}


def revenue_impact(df, effects: pd.DataFrame) -> pd.DataFrame:
    """Aug 1-28, 2025 ride-fee revenue: actual vs. a counterfactual with old prices.

    Counterfactual trips = actual trips / (1 + ride effect) per jurisdiction and segment;
    counterfactual revenue = those trips x the average fee at old prices. Membership fees
    are not included (they are not in the trip data).
    """
    lookup = effect_lookup(effects)
    m = (df.ride_date >= "2025-08-01") & (df.ride_date <= "2025-08-28")
    rows = []
    for j in ["DC", "MD", "VA"]:
        for seg, (rider, bike) in {**SEGMENTS, "Member classic": ("Member", "Classic")}.items():
            s = df[m & (df.jurisdiction == j) & (df.rider_type == rider) & (df.bike_type == bike)]
            trips, rev, rev_old = s.trips.sum(), s.est_revenue.sum(), s.revenue_at_old_prices.sum()
            e = lookup[j][seg]
            cf_trips = trips / (1 + e)
            rows.append({"jurisdiction": j, "segment": seg, "trips": trips, "counterfactual_trips": cf_trips,
                         "revenue": rev, "counterfactual_revenue": rev_old / trips * cf_trips})
    by = pd.DataFrame(rows)
    out = by.groupby("segment", sort=False)[["trips", "counterfactual_trips", "revenue", "counterfactual_revenue"]].sum()
    out.loc["Total"] = out.sum()
    out["ride_change_pct"] = 100 * (out.trips / out.counterfactual_trips - 1)
    out["revenue_change"] = out.revenue - out.counterfactual_revenue
    out["revenue_change_pct"] = 100 * (out.revenue / out.counterfactual_revenue - 1)
    by.to_csv(TAB / "revenue_by_jurisdiction.csv", index=False)
    return out.reset_index()


def price_scenarios(df, rd, effects) -> pd.DataFrame:
    """What-if curves for the dashboard: e-bike per-minute rates for members and casual riders.

    Constant-elasticity demand, elasticity = ln(1 + ride change) / ln(new avg fee / old avg fee),
    calibrated per area in two versions:
      "2-week": the main 2025-only estimate (riders' first reaction)
      "4-week": the DiD-with-2024 relative estimate over Aug 1-28 (DC: Aug 1-6), which lets
                slower reactions, especially casual riders', show up
    Only the e-bike rate moves; classic prices and rider switching are held fixed, so the
    curves are a guide near the observed prices, not a forecast far from them (the grid stays
    close to the old and new rates on purpose).
    """
    rel = effects[effects.measure == "relative"]
    did_dc = rel[(rel.area == "DC") & rel.post_window.str.startswith("Aug 1-6")].set_index("segment")["effect_pct"] / 100
    did_sub = rel[rel.area == "MD + VA"].set_index("segment")["effect_pct"] / 100
    variants = {"2-week": effect_lookup(rd), "4-week": {"DC": did_dc, "MD": did_sub, "VA": did_sub}}
    m = (df.ride_date >= "2025-08-01") & (df.ride_date <= "2025-08-28")
    rows = []
    for variant, lookup in variants.items():
        for area, js in {"DC": ["DC"], "MD + VA": ["MD", "VA"]}.items():
            for seg, rider, unlock, old_rate, new_rate, grid in [
                ("Member e-bike", "Member", 0.0, 0.10, 0.15, np.arange(0.08, 0.2201, 0.01)),
                ("Casual e-bike", "Casual", 1.0, 0.15, 0.35, np.arange(0.12, 0.4501, 0.01)),
            ]:
                s_ = df[m & df.jurisdiction.isin(js) & (df.rider_type == rider) & (df.bike_type == "E-bike")]
                trips = s_.trips.sum()
                billed_min = (s_.est_revenue.sum() / trips - unlock) / new_rate  # billed minutes per trip
                p_new, p_old = unlock + new_rate * billed_min, unlock + old_rate * billed_min
                elasticity = np.log(1 + lookup[js[0]][seg]) / np.log(p_new / p_old)
                for rate in np.round(grid, 2):
                    p_ = unlock + rate * billed_min
                    q = trips * (p_ / p_new) ** elasticity
                    rows.append({"elasticity_version": variant, "area": area, "segment": seg,
                                 "per_minute_rate": rate, "unlock_fee": unlock, "billed_minutes_per_trip": billed_min,
                                 "avg_fee_per_trip": p_, "projected_trips": q, "projected_revenue": p_ * q,
                                 "elasticity": elasticity,
                                 "rate_label": "current" if np.isclose(rate, new_rate) else
                                               "old" if np.isclose(rate, old_rate) else ""})
    return pd.DataFrame(rows)


def duration_shift(df) -> pd.DataFrame:
    """Average ride length before/after, MD + VA, member rides."""
    m = df.jurisdiction.isin(["MD", "VA"]) & (df.rider_type == "Member") & (df.yr == 2025)
    s = df[m].copy()
    s["period"] = np.where(in_window(s.mmdd, PRE), "pre", np.where(in_window(s.mmdd, POST), "post", None))
    s = s[s.period.notna()]
    g = s.groupby(["bike_type", "period"])[["ride_minutes", "trips"]].sum()
    g["avg_minutes"] = g.ride_minutes / g.trips
    return g["avg_minutes"].unstack()[["pre", "post"]]


# ---------- figures ----------

def fig_daily_md_va(df):
    """Daily member rides in MD + VA, e-bike vs classic, around the price change."""
    js = ["MD", "VA"]
    e = daily_series(df, js, "Member", "E-bike")
    c = daily_series(df, js, "Member", "Classic")
    w = (e.index >= "2025-07-01") & (e.index <= "2025-08-31")
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.plot(e[w].index, e[w], color=BLUE, label="Member e-bike rides")
    ax.plot(c[w].index, c[w], color=ORANGE, label="Member classic rides")
    ax.axvline(pd.Timestamp(PRICE_DATE), color=INK2, lw=1, ls="--")
    ax.text(pd.Timestamp(PRICE_DATE), ax.get_ylim()[1] * 0.97, "  New prices, Aug 1\n  member e-bike \\$0.10 → \\$0.15/min",
            va="top", fontsize=9, color=INK2)
    ax.text(e[w].index[-1], e[w].iloc[-1], " E-bike", color=INK, fontsize=9, va="center")
    ax.text(c[w].index[-1], c[w].iloc[-1], " Classic", color=INK, fontsize=9, va="center")
    ax.set_title("Member e-bike rides in Maryland and Virginia dropped the day prices rose")
    ax.set_ylabel("Rides per day")
    ax.set_ylim(bottom=0)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %-d"))
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.12), ncol=2)
    fig.tight_layout()
    fig.savefig(FIG / "01_md_va_member_rides.png", dpi=160)
    plt.close(fig)


def fig_event_study(df):
    """Weekly e-bike/classic member ratio, 2025 relative to 2024, indexed to July."""
    fig, ax = plt.subplots(figsize=(9, 4.2))
    colors = {"MD + VA": BLUE, "DC": ORANGE}
    for label, js in {"MD + VA": ["MD", "VA"], "DC": ["DC"]}.items():
        e = daily_series(df, js, "Member", "E-bike")
        c = daily_series(df, js, "Member", "Classic")
        r = pd.DataFrame({"e": e, "c": c})
        r["yr"], r["wk"] = r.index.year, r.index.isocalendar().week.values
        wk = r.groupby(["yr", "wk"])[["e", "c"]].sum()
        ratio = np.log(wk.e / wk.c).unstack(0)
        rel = (ratio[2025] - ratio[2024]).loc[22:40]
        base = rel.loc[27:30].mean()  # July weeks
        idx = 100 * (np.exp(rel - base) - 1)
        ax.plot(idx.index, idx.values, color=colors[label], marker="o", ms=4, label=label)
        ax.text(idx.index[-1] + 0.2, idx.values[-1], label, color=INK, fontsize=9, va="center")
    ax.axhline(0, color=INK2, lw=0.8)
    ax.axvline(31, color=INK2, lw=1, ls="--")
    ax.text(31.1, ax.get_ylim()[0] * 0.92, " Week of Aug 1", fontsize=9, color=INK2)
    ax.set_title("E-bike rides relative to classic, 2025 vs. same week of 2024")
    ax.set_xlabel("ISO week of year")
    ax.xaxis.set_major_locator(matplotlib.ticker.MultipleLocator(2))
    ax.set_ylabel("% change vs. July baseline")
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.15), ncol=2)
    fig.tight_layout()
    fig.savefig(FIG / "02_event_study.png", dpi=160)
    plt.close(fig)


def fig_surge(df):
    """DC vs suburban member classic rides (price unchanged), 2025 / 2024 ratio."""
    fig, ax = plt.subplots(figsize=(9, 4.2))
    for label, js, color in [("DC", ["DC"], ORANGE), ("MD + VA", ["MD", "VA"], BLUE)]:
        s = daily_series(df, js, "Member", "Classic")
        a = s[s.index.year == 2025].rolling(7, center=True).mean()
        b = s[s.index.year == 2024].rolling(7, center=True).mean()
        b.index = b.index + pd.DateOffset(years=1)
        yoy = 100 * (a / b - 1)
        yoy = yoy[(yoy.index >= "2025-06-15") & (yoy.index <= "2025-09-20")]
        ax.plot(yoy.index, yoy, color=color, label=label)
        ax.text(yoy.index[-1], yoy.iloc[-1], f" {label}", color=INK, fontsize=9, va="center")
    ax.axhline(0, color=INK2, lw=0.8)
    for d, t in [(PRICE_DATE, "Prices"), (SURGE_DATE, "Federal surge"), (date(2025, 8, 11), "Guard")]:
        ax.axvline(pd.Timestamp(d), color=INK2, lw=1, ls="--")
        ax.text(pd.Timestamp(d), ax.get_ylim()[0], f" {t}", fontsize=8, color=INK2, va="bottom", rotation=90)
    ax.annotate("2024 storm days\nlower the baseline", (pd.Timestamp("2025-08-07"), 37), xytext=(pd.Timestamp("2025-08-16"), 38),
                fontsize=8, color=INK2, arrowprops={"arrowstyle": "-", "color": INK2, "lw": 0.8})
    ax.set_title("Member classic rides (price unchanged): DC tracked the suburbs through August")
    ax.set_ylabel("Change vs. same days of 2024 (%)")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %-d"))
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.12), ncol=2)
    fig.tight_layout()
    fig.savefig(FIG / "03_dc_surge.png", dpi=160)
    plt.close(fig)


def fig_scenarios(sc):
    """System-wide (DC + MD + VA) projected ride-fee revenue by e-bike per-minute rate."""
    tot = sc.groupby(["elasticity_version", "segment", "per_minute_rate"], as_index=False)["projected_revenue"].sum()
    labels = sc[sc.area == "DC"][["elasticity_version", "segment", "per_minute_rate", "rate_label"]]
    tot = tot.merge(labels, on=["elasticity_version", "segment", "per_minute_rate"])
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.3))
    for ax, seg in zip(axes, ["Member e-bike", "Casual e-bike"]):
        for variant, color in [("2-week", BLUE), ("4-week", ORANGE)]:
            s_ = tot[(tot.segment == seg) & (tot.elasticity_version == variant)]
            ax.plot(s_.per_minute_rate, s_.projected_revenue / 1e3, color=color, label=f"{variant} response")
            ax.text(s_.per_minute_rate.iloc[-1], s_.projected_revenue.iloc[-1] / 1e3, f" {variant}",
                    fontsize=8, color=INK, va="center")
            cur = s_[s_.rate_label == "current"]
            ax.plot(cur.per_minute_rate, cur.projected_revenue / 1e3, "o", color=color, ms=8,
                    markeredgecolor=SURFACE, markeredgewidth=2)
        cur_rate = tot[(tot.segment == seg) & (tot.rate_label == "current")].per_minute_rate.iloc[0]
        old_rate = tot[(tot.segment == seg) & (tot.rate_label == "old")].per_minute_rate.iloc[0]
        for r, t in [(cur_rate, "current"), (old_rate, "old")]:
            ax.axvline(r, color=INK2, lw=0.8, ls=":")
            ax.text(r, 0, f" {t} \\${r:.2f}", fontsize=8, color=INK2, va="bottom", rotation=90)
        ax.set_title(f"{seg} ride fees by per-minute rate", fontsize=11)
        ax.set_xlabel("Per-minute rate (\\$)")
        ax.set_ylabel("Projected 4-week revenue (\\$ thousands)")
        ax.set_ylim(bottom=0)
        ax.set_xlim(right=ax.get_xlim()[1] + 0.03)
    axes[0].legend(loc="upper left", bbox_to_anchor=(0, -0.16), ncol=2)
    fig.tight_layout()
    fig.savefig(FIG / "04_price_scenarios.png", dpi=160)
    plt.close(fig)


def main() -> None:
    for p in (FIG, TAB, TBL):
        p.mkdir(parents=True, exist_ok=True)
    df = load()

    effects = price_effects(df)
    surge = surge_effects(df)
    prices = price_changes(df)
    rd = rdit_effects(df)
    revenue = revenue_impact(df, rd)
    scenarios = price_scenarios(df, rd, effects)
    durations = duration_shift(df)

    effects.round(3).to_csv(TBL / "price_effects_did_2024.csv", index=False)
    surge.round(3).to_csv(TBL / "surge_effects.csv", index=False)
    prices.round(3).to_csv(TBL / "price_changes.csv")
    revenue.round(2).to_csv(TBL / "revenue_impact.csv", index=False)
    durations.round(2).to_csv(TBL / "ride_length.csv")
    rd.round(3).to_csv(TBL / "price_effects_main.csv", index=False)

    # Tableau extracts
    df.drop(columns=["mmdd", "median_minutes"]).round(2).to_csv(TAB / "daily_segments.csv", index=False)  # medians do not add up
    scenarios.round(4).to_csv(TAB / "price_scenarios.csv", index=False)
    rd.round(3).to_csv(TAB / "price_effects.csv", index=False)
    revenue.round(2).to_csv(TAB / "revenue_impact.csv", index=False)
    pd.read_csv(TAB / "revenue_by_jurisdiction.csv").round(2).to_csv(TAB / "revenue_by_jurisdiction.csv", index=False)
    con = duckdb.connect(str(ROOT / "data" / "cabi.duckdb"), read_only=True)
    con.sql("SELECT * FROM fct_station_month").df().round(2).to_csv(TAB / "station_month.csv", index=False)
    n_trips = con.execute("SELECT count(*) FROM fct_trips").fetchone()[0]
    con.close()

    fig_daily_md_va(df)
    fig_event_study(df)
    fig_surge(df)
    fig_scenarios(scenarios)

    def pick(area, seg, measure, window_prefix="Aug 1"):
        r = effects[(effects.area == area) & (effects.segment == seg) & (effects.measure == measure)
                    & effects.post_window.str.startswith(window_prefix)]
        return r.iloc[0][["effect_pct", "ci_low_pct", "ci_high_pct", "p_value"]].to_dict()

    results = {
        "trips_analyzed": int(n_trips),
        "date_range": [str(df.ride_date.min().date()), str(df.ride_date.max().date())],
        "did_ebike_vs_classic": {a: pick(a, "Member e-bike", "relative") for a in ["MD", "MD + VA", "VA"]}
        | {"DC (Aug 1-6)": pick("DC", "Member e-bike", "relative", "Aug 1-6")},
        "did_level_effects_md_va": {s: pick("MD + VA", s, "level") for s in [*SEGMENTS, "Member classic"]},
        "did_level_effects_dc_pre_surge": {s: pick("DC", s, "level", "Aug 1-6") for s in [*SEGMENTS, "Member classic"]},
        "main_price_effects": rd.to_dict("records"),
        "surge": surge.to_dict("records"),
        "price_changes": prices.to_dict("index"),
        "revenue": revenue.to_dict("records"),
        "elasticities": scenarios.groupby(["elasticity_version", "area", "segment"])["elasticity"].first().reset_index().to_dict("records"),
        "ride_length_md_va_member": durations.to_dict("index"),
    }
    (OUT / "results.json").write_text(json.dumps(results, indent=2, default=float))

    pd.set_option("display.width", 220)
    print(f"Trips analyzed: {n_trips:,}\n")
    print("Robustness: DiD with 2024 (relative = vs member classic, level = own count):")
    print(effects.round(1).to_string(index=False), "\n")
    print("MAIN price effects, 2025 only (vs member classic, same days):")
    print(rd.round(1).to_string(index=False), "\n")
    print("DC surge effects (baseline Aug 1-6, post Aug 7-Sep 3):")
    print(surge.round(1).to_string(index=False), "\n")
    print("Average fee per trip, Aug 1-28 2025 mix:")
    print(prices.round(2).to_string(), "\n")
    print("Revenue impact, Aug 1-28 2025 (ride fees only):")
    print(revenue.round(1).to_string(index=False), "\n")
    print(scenarios.groupby(["elasticity_version", "area", "segment"])["elasticity"].first().round(2).to_string())
    print("Ride length (min), MD + VA members:\n", durations.round(1).to_string())


if __name__ == "__main__":
    main()
