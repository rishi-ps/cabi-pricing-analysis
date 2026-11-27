# Capital Bikeshare Pricing Impact Analysis

**Did Capital Bikeshare's August 2025 price increase pay off, and how did riders respond?**

Built with SQL (DuckDB) and Python (statsmodels) on 12.8 million public trip records from 2024–2025. The repo also includes data for a Tableau dashboard and a guide to building it.

**[View the dashboard](https://rishi-ps.github.io/dashboards/cabi-pricing.html)**: an interactive page with the results, a rider-response explorer by area, and a simulator for different e-bike rates.

## The short version

On **August 1, 2025**, Capital Bikeshare (CaBi) raised prices across the Washington, DC region. Measuring the effect is hard because a week later, on August 7, a federal law-enforcement surge began in DC, followed by a National Guard deployment on August 11. Both the price rise and the surge could have cut DC ridership in the same weeks. In statistics this is called a **confounder**: a second event that gets mixed up with the one you want to measure.

To separate the two, this project uses two comparisons:

1. **Maryland and Virginia stations.** They got the same new prices but no surge, so any change there comes from prices alone.
2. **Rides whose price didn't change.** Members ride classic bikes free for the first 45 minutes, before and after August 1. These rides share the same streets, weather and days as the rides whose price went up, so they show what would have happened without the price change.

**Results:**
- The new prices earned **60% more ride-fee revenue** in the first four weeks (about $1.54M vs. $0.96M), even though there were **13% fewer rides**.
- Visitors and occasional riders barely reacted to a near-doubling of their fares.
- Members cut their e-bike rides sharply, especially in the suburbs.
- After accounting for prices, the surge had no clear extra effect on DC ridership in August.

![Member e-bike rides in Maryland and Virginia dropped the day prices rose](outputs/figures/01_md_va_member_rides.png)

## Background

Two kinds of riders:
- **Members** pay an annual fee.
- **Casual riders** pay per ride. They are mostly visitors and occasional riders.

Two kinds of bikes: **classic** (pedal) and **e-bike** (electric).

The new prices, from CaBi's [2025 price update](https://capitalbikeshare.com/blog/2025priceupdate):

| Ride type | Before Aug 1, 2025 | From Aug 1, 2025 | Average fee per ride (old → new) |
|---|---|---|---|
| Casual classic | $1 + $0.05/min | $1 + $0.15/min | $2.38 → $5.13 (+116%) |
| Casual e-bike | $1 + $0.15/min | $1 + $0.35/min | $3.37 → $6.52 (+94%) |
| Member classic | free first 45 min, then $0.05/min | unchanged | $0.05 → $0.05 |
| Member e-bike | $0.10/min | $0.15/min | $1.22 → $1.83 (+50%) |
| Annual membership | $95 | $120 | |

Average fees are for rides taken August 1–28, 2025, priced under each schedule.

## Key findings

How to read the table:
- Each ride number is the change in rides after August 1, **measured against member classic rides**, whose price didn't change.
- The range in brackets is the **95% confidence interval**: the range the true effect most likely falls in.

| What was measured | Result |
|---|---|
| Member e-bike rides, Maryland + Virginia, first two weeks | **−48%** (−52% to −43%) |
| Member e-bike rides, Maryland only | **−59%** (−64% to −53%) |
| Member e-bike rides, DC (Aug 1–6, before the surge) | **−22%** (−27% to −17%) |
| Casual rides (fares roughly doubled) | Little change in the first two weeks; about −15% for casual e-bikes in Maryland + Virginia over four weeks |
| Length of member e-bike rides, Maryland + Virginia | 15.8 → 13.5 minutes (−14%); classic rides unchanged at 14.7 |
| Extra DC ride loss from the surge, after removing the price effect | −5% vs. the suburbs, **not statistically significant** (−12% to +4%) |
| Ride-fee revenue, Aug 1–28, 2025 | **+60%** vs. what the old prices would have earned (about $1.54M vs. $0.96M), with 13% fewer rides |
| Price elasticity, member e-bike | −0.6 (DC) to −1.6 (Maryland + Virginia) at two weeks; −1.2 to −2.1 at four weeks |

**Price elasticity** is the percent change in rides for each 1% change in price.
- Below 1 (ignoring the minus sign): riders barely react, so raising prices brings in more money.
- Above 1: riders leave faster than the price rises, so revenue falls.
- About 1: the **revenue-neutral point**, where revenue stays about the same.

## What it means for pricing

1. **The casual price increase was a clear win.** Casual riders barely reacted to a near-doubling of their fares, so casual ride-fee revenue roughly doubled.
2. **The member e-bike rate is at, or already past, the point where raising it stops paying off.** Suburban members cut e-bike rides about as much as the price rose (elasticity near or above 1). They also switched to classic bikes and took shorter rides. Over two weeks, member e-bike revenue rose about 10%, but the four-week estimates point to a loss. A further increase would most likely lose riders without adding revenue.
3. **One rate doesn't fit the whole region.** Suburban members are about 1.7 to 2.7 times as price-sensitive as DC members, likely because suburban trips are longer and more optional. A lower suburban e-bike rate, or a cap on the cost of each ride, would win back riders at little cost.
4. **The surge had less effect on ridership than the headlines suggested.** After removing the price effect, DC's rides tracked the suburbs through August. A gap opened in September, but other things changed then too (see Limitations).

## Method

### Data

- **Trips:** CaBi's public monthly trip files, January 2024 – December 2025.
  - 12,776,970 records; 12,502,176 remain after cleaning.
  - Cleaning keeps rides of 1 minute to 24 hours, on classic bikes or e-bikes, that start within 2 km of the station network.
- **Stations and locations:** CaBi's live station feed (GBFS: `station_information`, `system_regions`). It's used to tag each trip as DC, Maryland or Virginia.
  - 2.5M e-bike rides started away from a dock, and some stations have since closed.
  - Those trips take the location of the nearest current station.
- **Prices:** the schedule in the Background table above.

### How the price effect is measured

The question is how many rides there would have been without the price change. That number can't be observed, so it's estimated from a **comparison group**: **member classic rides**, whose price didn't change.

For each day, the model divides the rides whose price rose by the member classic rides. If that ratio falls after August 1, the drop can be put down to the price rather than weather, holidays or the surge, on the assumption that those affect both groups equally.

The model controls for day of the week. It uses **Newey-West standard errors**, which keep confidence intervals honest when one day's ridership is related to the next day's.

- **Main estimate (2025 only):** compares the 14 days before August 1 with the 14 days after. In DC, the "after" window stops on August 6, before the surge began.
- **Separating prices from the surge:** this is a **difference-in-differences**, which compares two changes rather than two levels.
  - Baseline: **August 1–6**, when the new prices were in place but the surge hadn't started.
  - Comparison: August 7 – September 3, DC stations vs. suburban stations, 2025 vs. 2024.
  - Prices are the same in both windows, so only the surge's effect is left.
  - Suburban trips that end in DC are left out, because those riders also went through the surge.
- **Robustness check:** the same analysis using the same weeks of 2024 as a seasonal baseline (July 4–31 vs. August 1–28).
  - It gives larger drops: member e-bike −57% in Maryland + Virginia, −73% in Maryland.
  - But these overstate the effect: CaBi was adding e-bikes in summer 2024, so e-bike rides were already trending differently before the price change (visible in the chart below).
  - That's why the headline uses the 2025-only estimate.

![E-bike rides relative to classic, 2025 vs. same week of 2024](outputs/figures/02_event_study.png)

![Member classic rides, DC vs. suburbs](outputs/figures/03_dc_surge.png)

### Revenue

1. Every trip gets a fee under the prices in force when it started, billed per started minute.
2. To estimate what the old prices would have earned, the number of rides is scaled back up by the measured drop (actual rides ÷ (1 + effect)), separately for each location and rider type. Those rides are then priced at the old rates.
3. The chart below shows how revenue would change at different e-bike rates. It assumes riders react to each price change in the same proportion, using the measured elasticity. There are two versions, one fitted to the two-week response and one to the four-week response.

![Projected ride-fee revenue by e-bike rate](outputs/figures/04_price_scenarios.png)

## Limitations

- **Fees are estimates.**
  - The data doesn't show who has a day pass, a Capital Bikeshare for All (discounted) membership or a corporate membership.
  - So every casual ride is priced as a single ride, which overstates casual revenue, and every member ride at standard member rates.
  - Out-of-station parking fees are ignored.
- **Membership revenue isn't included.** The annual fee rose from $95 to $120, but membership sales aren't in the trip data.
- **The lost e-bike rides are slightly overstated, so the revenue gain is, if anything, understated.** Some members switched from e-bikes to classic bikes, which raised the comparison group.
- **E-bike supply isn't observed.** If Lyft, which runs CaBi, moved e-bikes out of the suburbs at the same time, part of the suburban drop would come from fewer bikes, not higher prices.
- **September has other confounders**, such as federal job cuts, the National Guard staying on, and then the October government shutdown. That's why the analysis stops in early September.

## Project structure

```
src/01_download.py      download monthly trip files -> slim Parquet (data/raw/)
src/02_stations.py      station feed -> DC / MD / VA lookup (data/ref/stations.csv)
src/03_build_db.py      run the SQL models into data/cabi.duckdb
sql/01_stg_trips.sql    cleaning; assigns a location to docked, dockless and closed-station trips
sql/02_marts.sql        ride-fee estimates, daily and station-month tables
src/04_analysis.py      estimates, revenue, scenarios, charts, Tableau data
src/05_build_dashboard.py  result tables -> dashboard/cabi_pricing_dashboard.html
dashboard/              interactive dashboard (template/ holds its HTML, CSS and JavaScript)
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
python src/05_build_dashboard.py          # interactive dashboard
```

`02_stations.py` reads the live station feed, so station counts can change slightly as CaBi adds stations.
