-- Ride-fee estimate per trip under the price schedule in force when the ride started.
-- Source: capitalbikeshare.com/blog/2025priceupdate (new prices effective 2025-08-01).
--
--                      Old (to Jul 31 2025)          New (from Aug 1 2025)
-- Casual classic       $1 unlock + $0.05/min         $1 unlock + $0.15/min
-- Casual e-bike        $1 unlock + $0.15/min         $1 unlock + $0.35/min
-- Member classic       free first 45 min, $0.05/min after (unchanged)
-- Member e-bike        $0.10/min                     $0.15/min
--
-- Limits (documented in the README): casual riders are priced as single rides (the data
-- cannot tell day-pass holders apart), membership fees are not trip revenue, out-of-station
-- parking fees and Capital Bikeshare for All discounts are ignored. Billing is per started
-- minute, so minutes are rounded up.

CREATE OR REPLACE MACRO ride_fee(rider_type, bike_type, minutes, new_prices) AS
    CASE
        WHEN rider_type = 'Casual' AND bike_type = 'Classic'
            THEN 1 + ceil(minutes) * CASE WHEN new_prices THEN 0.15 ELSE 0.05 END
        WHEN rider_type = 'Casual' AND bike_type = 'E-bike'
            THEN 1 + ceil(minutes) * CASE WHEN new_prices THEN 0.35 ELSE 0.15 END
        WHEN rider_type = 'Member' AND bike_type = 'Classic'
            THEN greatest(ceil(minutes) - 45, 0) * 0.05
        WHEN rider_type = 'Member' AND bike_type = 'E-bike'
            THEN ceil(minutes) * CASE WHEN new_prices THEN 0.15 ELSE 0.10 END
    END;

CREATE OR REPLACE TABLE fct_trips AS
SELECT
    *,
    ride_fee(rider_type, bike_type, duration_min, started_at >= TIMESTAMP '2025-08-01') AS est_fee,
    ride_fee(rider_type, bike_type, duration_min, false) AS fee_at_old_prices,
    ride_fee(rider_type, bike_type, duration_min, true)  AS fee_at_new_prices
FROM stg_trips
WHERE jurisdiction IS NOT NULL;

-- One row per day x jurisdiction x bike type x rider type: the main analysis grain.
CREATE OR REPLACE TABLE fct_daily AS
SELECT
    ride_date,
    year(ride_date)  AS yr,
    month(ride_date) AS mon,
    jurisdiction,
    bike_type,
    rider_type,
    price_regime,
    ends_in_dc,
    count(*)                       AS trips,
    sum(duration_min)              AS ride_minutes,
    median(duration_min)           AS median_minutes,
    sum(est_fee)                   AS est_revenue,
    sum(fee_at_old_prices)         AS revenue_at_old_prices,
    sum(is_dockless_start::INT)    AS dockless_starts
FROM fct_trips
GROUP BY ALL;

-- Station x month, for the Tableau map.
CREATE OR REPLACE TABLE fct_station_month AS
SELECT
    date_trunc('month', t.ride_date) AS month,
    s.short_name AS station_id, s.name AS station_name, s.lat, s.lon, s.jurisdiction,
    t.bike_type, t.rider_type,
    count(*) AS trips,
    sum(t.est_fee) AS est_revenue
FROM fct_trips t
JOIN dim_station s ON t.start_station_id = s.short_name
GROUP BY ALL;
