# Tableau dashboard: build guide

The dashboard answers one question for a pricing team: **what did the August 2025 price change do to rides and revenue, and what would a different e-bike rate do?** All data comes from `outputs/tableau/` (regenerate with `python src/04_analysis.py`). Tableau Public (free) is enough; publish to your Tableau Public profile and link it from the README.

## Data sources

Connect each CSV as its own data source (Text file). No joins are needed.

| File | Grain | Use |
|---|---|---|
| `daily_segments.csv` | day × jurisdiction × bike type × rider type × ends-in-DC | Trends, KPIs, revenue over time |
| `revenue_by_jurisdiction.csv` | jurisdiction × segment, Aug 1–28, 2025 | Actual vs. old-price revenue |
| `price_scenarios.csv` | elasticity version × area × segment × per-minute rate | What-if rate curve |
| `price_effects.csv` | area × segment | Effect estimates with confidence intervals |
| `station_month.csv` | station × month × bike × rider | Map |

Set `ride_date` and `month` to Date, `jurisdiction` to a dimension, and `lat` / `lon` to Latitude / Longitude.

## Calculated fields

In `daily_segments`:

```
Segment            = [rider_type] + " " + IF [bike_type] = "E-bike" THEN "e-bike" ELSE "classic" END
Revenue per ride   = SUM([est_revenue]) / SUM([trips])
Avg ride minutes   = SUM([ride_minutes]) / SUM([trips])
E-bike share       = SUM(IF [bike_type] = "E-bike" THEN [trips] END) / SUM([trips])
Period             = IF [ride_date] >= #2025-08-01# THEN "After Aug 1, 2025" ELSE "Before" END
```

In `revenue_by_jurisdiction`:

```
Revenue change     = SUM([revenue]) - SUM([counterfactual_revenue])
Revenue change %   = SUM([revenue]) / SUM([counterfactual_revenue]) - 1
Ride change %      = SUM([trips]) / SUM([counterfactual_trips]) - 1
```

In `price_scenarios`, add a string parameter **Elasticity version** (values `2-week`, `4-week`, default `2-week`) and a filter field:

```
Version filter     = [elasticity_version] = [Elasticity version]
```

Optional, for a live slider instead of the precomputed grid: a float parameter **E-bike rate** (0.08–0.45, step 0.01) and

```
Slider fee         = [unlock_fee] + [E-bike rate] * [billed_minutes_per_trip]
Slider trips       = [projected_trips] / POWER([avg_fee_per_trip] / [Slider fee], [elasticity])
Slider revenue     = [Slider fee] * [Slider trips]
```

(Use it on the rows where `rate_label = "current"` so each area and segment counts once.)

## Sheets

1. **KPI tiles** (`revenue_by_jurisdiction`, filter segment ≠ Total): actual ride-fee revenue, revenue change %, ride change %. Three text tiles side by side.
2. **Daily rides by segment** (`daily_segments`): `ride_date` (exact day) on Columns, `SUM(trips)` on Rows, `Segment` on Color, filters for jurisdiction (default MD + VA) and date (Jul 1 – Aug 31, 2025). Add a reference line at Aug 1, 2025 labeled "New prices".
3. **Revenue: actual vs. old prices** (`revenue_by_jurisdiction`): segment on Rows, `SUM(revenue)` and `SUM(counterfactual_revenue)` as side-by-side bars (Measure Names on Color), jurisdiction as a filter.
4. **E-bike rate what-if** (`price_scenarios`): `per_minute_rate` on Columns, `SUM(projected_revenue)` on Rows, `segment` on Columns as a second pill (or as a filter), `Version filter` = True, `area` as a filter (both selected = system-wide). Mark the points where `rate_label` is "old" or "current" with a dual-axis circle or annotations.
5. **Price sensitivity** (`price_effects`): `segment` × `area` on Rows, `effect_pct` as a dot, with `ci_low_pct` and `ci_high_pct` as a reference band or Gantt bar for the confidence interval.
6. **Station map** (`station_month`): `lon` / `lat`, size = `SUM(trips)`, color = `jurisdiction`, filter `month` to Aug 2025 and a bike-type filter.

## Dashboard layout

- Title: "Capital Bikeshare: August 2025 price change"
- Subtitle: one line with the headline, e.g. "Member e-bike rides fell 48% vs. classic in MD + VA; ride-fee revenue rose 60%."
- Row 1: KPI tiles.
- Row 2: daily rides (wide) | revenue actual vs. old prices.
- Row 3: e-bike rate what-if with the Elasticity version parameter control | price sensitivity.
- Optional second tab: station map.
- Filters in one row at the top: jurisdiction, rider type.
- Footnote: "Ride fees estimated from public trip data and published prices; membership fees not included. Casual rides priced as single rides."

Use the same two colors as the README charts: e-bike / treated `#2a78d6`, classic / comparison `#eb6834`.
