# Capital Bikeshare Pricing Impact Analysis

**How did Capital Bikeshare's August 2025 price increase change ridership and revenue?**

On August 1, 2025, Capital Bikeshare (CaBi) raised prices across the Washington, DC region. Six days later, a federal law-enforcement surge began in DC, followed by a National Guard deployment on August 11. Both events hit DC ridership at almost the same moment. This project separates the two, using 12.8 million public trip records (2024–2025), SQL (DuckDB) and Python (statsmodels), with dashboard-ready data and a build guide for Tableau.

![Member e-bike rides in Maryland and Virginia dropped the day prices rose](outputs/figures/01_md_va_member_rides.png)

## Key findings

| | Result |
|---|---|
| Member e-bike rides vs. classic, Maryland + Virginia | **−48%** (95% CI −52% to −43%) in the two weeks after Aug 1 |
| Same, Maryland only | **−59%** (−64% to −53%) |
| Same, DC (Aug 1–6, before the surge) | **−22%** (−27% to −17%) |
| Casual riders (single-ride prices roughly doubled) | Little change in the first two weeks; about −15% in MD + VA over four weeks |
| Member e-bike ride length, MD + VA | 15.8 → 13.5 minutes (−14%); classic rides unchanged at 14.7 |
| Extra DC ride loss from the surge, after netting out prices | −5% vs. suburban stations, **not statistically significant** (CI −12% to +4%) |
| Ride-fee revenue, Aug 1–28, 2025 | **+60%** vs. old prices (about $1.54M vs. $0.96M), with 13% fewer rides |
| Implied price elasticity, member e-bike | −0.6 (DC) to −1.6 (MD + VA) at two weeks; −1.2 to −2.1 at four weeks |

**What it means for pricing**

1. **Casual pricing was a clear revenue win.** Casual riders (mostly visitors) barely reacted to a near-doubling of ride fees, so casual ride-fee revenue roughly doubled.
2. **The member e-bike rate is at or past the revenue-neutral point.** Suburban members cut e-bike rides about as much as the price rose (elasticity near or above 1), switched to classic bikes and took shorter rides. Member e-bike ride-fee revenue rose about 10% on the two-week response, but the four-week estimates point to a loss. A further increase would most likely lose riders without adding revenue.
3. **One rate does not fit the whole region.** Suburban members are about 1.7 to 2.7 times as price-sensitive as DC members (longer, more optional trips). A lower suburban e-bike rate, or a cap per ride, would win back riders at little cost.
4. **The surge story is weaker than the headlines.** Once prices are accounted for, DC's price-unaffected rides tracked the suburbs through August. A gap opened in September, but other things changed then too (see limitations).

## Method

### Data

- **Trips:** CaBi's public monthly files, January 2024 – December 2025: 12,776,970 records, of which 12,502,176 remain after cleaning (rides of 1 minute to 24 hours, classic and e-bikes only, located within 2 km of the network).
- **Stations and jurisdictions:** CaBi's live GBFS feed (`station_information`, `system_regions`). 2.5M e-bike rides start away from a dock and some stations have since closed; those trips get the jurisdiction of the nearest current station.
- **Prices:** CaBi's [2025 price update](https://capitalbikeshare.com/blog/2025priceupdate):

| Ride type | Before Aug 1, 2025 | From Aug 1, 2025 |
|---|---|---|
| Casual classic | $1 + $0.05/min | $1 + $0.15/min |
| Casual e-bike | $1 + $0.15/min | $1 + $0.35/min |
| Member classic | free first 45 min, then $0.05/min | unchanged |
| Member e-bike | $0.10/min | $0.15/min |
| Annual membership | $95 | $120 |

### Identification

The key comparison group is **member classic rides**. Their price did not change, and they share the same streets, weather and day as the rides whose price went up. Each estimate compares the daily ratio *(price-hit rides ÷ member classic rides)* before and after Aug 1, controlling for day of week, with Newey-West standard errors.

- **Main estimate (2025 only):** the 14 days before Aug 1 vs. the 14 days after. In DC, the post window stops on Aug 6, before the surge. This needs no 2024 baseline.
- **Separating prices from the surge:** Maryland and Virginia stations got the same new prices but no surge, so they give the clean price effect. To measure the surge, the baseline is **Aug 1–6** (new prices, no surge), compared with Aug 7 – Sep 3, DC vs. suburban stations, 2025 vs. 2024. The price change is present in both windows, so it cancels out. Suburban trips that end in DC are excluded from the comparison group because those riders were exposed to the surge too.
- **Robustness:** a difference-in-differences using the same weeks of 2024 as a seasonal control (Jul 4–31 vs. Aug 1–28). It gives larger effects (member e-bike vs. classic −57% in MD + VA, −73% in MD) but is biased upward: 2024's summer e-bike fleet growth creates a pre-trend, visible below. That's why the 2025-only estimate is the headline.

![E-bike rides relative to classic, 2025 vs. same week of 2024](outputs/figures/02_event_study.png)

![Member classic rides, DC vs. suburbs](outputs/figures/03_dc_surge.png)

### Revenue

Every trip gets a ride fee under the schedule in force when it started (billed per started minute), plus what it would have cost under the old prices. The counterfactual revenue for Aug 1–28, 2025 divides actual trips by (1 + estimated ride effect) for each jurisdiction and segment, then prices those trips at the old rates. The price-response curves for the dashboard use a constant-elasticity demand model, calibrated in two versions (2-week and 4-week response).

![Projected ride-fee revenue by e-bike rate](outputs/figures/04_price_scenarios.png)

## Limitations

- **Fees are estimates.** The data can't distinguish day-pass holders, Capital Bikeshare for All members or corporate members, so every casual ride is priced as a single ride (which overstates casual revenue) and every member ride at standard member rates. Out-of-station parking fees are ignored.
- **Membership revenue is missing.** The annual fee rose from $95 to $120, but membership sales aren't in the trip data.
- **Comparing against member classic rides overstates lost e-bike rides a little**, because some riders switched to classic bikes and raised the comparison group. That makes the revenue gain conservative.
- **E-bike supply isn't observed.** If Lyft moved e-bikes out of the suburbs at the same time, part of the suburban drop would be supply, not price.
- **September has other confounders** (federal job cuts, the National Guard staying on, the October government shutdown), so the analysis stops at early September.

## Project structure

```
src/01_download.py      download monthly trip zips -> slim Parquet (data/raw/)
src/02_stations.py      GBFS stations -> jurisdiction lookup (data/ref/stations.csv)
src/03_build_db.py      run the SQL models into data/cabi.duckdb
sql/01_stg_trips.sql    cleaning, jurisdiction for docked / dockless / retired-station trips
sql/02_marts.sql        ride-fee estimates, daily and station-month fact tables
src/04_analysis.py      estimates, revenue, scenarios, figures, Tableau extracts
outputs/tables/         result tables (CSV)
outputs/figures/        charts used above
outputs/tableau/        data sources for the Tableau dashboard
docs/tableau_dashboard.md  how the dashboard is built
```

## Reproduce

Needs Python 3.11+ and about 1 GB of disk space.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python src/01_download.py 202401 202512   # ~340 MB of Parquet, a few minutes
python src/02_stations.py
python src/03_build_db.py
python src/04_analysis.py
```

`02_stations.py` reads the live GBFS feed, so station counts can drift slightly as CaBi adds stations.
