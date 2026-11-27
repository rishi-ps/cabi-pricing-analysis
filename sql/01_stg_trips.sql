-- Cleaned trips with a jurisdiction for every ride.
-- Docked starts use the station's GBFS region; dockless e-bike starts (no station id)
-- use the nearest station to the start coordinates.

CREATE OR REPLACE TABLE dim_station AS
SELECT short_name, name, lat, lon, region, jurisdiction, jurisdiction_source
FROM read_csv('data/ref/stations.csv', header = true, types = {'short_name': 'VARCHAR'});

CREATE OR REPLACE VIEW raw_trips AS
SELECT * FROM read_parquet('data/raw/trips_*.parquet');

-- Nearest current station for each start point that has no station match: dockless
-- e-bike starts, and starts at stations retired before today's GBFS snapshot.
-- Points are rounded to ~100 m and computed once each instead of once per trip.
CREATE OR REPLACE TABLE fallback_points AS
WITH pts AS (
    SELECT DISTINCT round(r.start_lat, 3) AS plat, round(r.start_lng, 3) AS plng
    FROM raw_trips r
    LEFT JOIN dim_station s ON r.start_station_id = s.short_name
    WHERE s.short_name IS NULL AND r.start_lat IS NOT NULL AND r.start_lng IS NOT NULL
),
ranked AS (
    SELECT
        p.plat, p.plng, s.jurisdiction,
        -- equirectangular distance in km, accurate enough at this scale
        111.0 * sqrt(power(p.plat - s.lat, 2) + power((p.plng - s.lon) * cos(radians(38.9)), 2)) AS km,
        row_number() OVER (
            PARTITION BY p.plat, p.plng
            ORDER BY power(p.plat - s.lat, 2) + power((p.plng - s.lon) * cos(radians(38.9)), 2)
        ) AS rk
    FROM pts p CROSS JOIN dim_station s
)
SELECT plat, plng, jurisdiction, km FROM ranked WHERE rk = 1;

CREATE OR REPLACE VIEW stg_trips AS
WITH t AS (
    SELECT
        r.rideable_type,
        r.member_casual,
        r.started_at,
        r.start_station_id,
        date_diff('second', r.started_at, r.ended_at) / 60.0 AS duration_min,
        CASE
            WHEN s.short_name IS NOT NULL THEN s.jurisdiction
            WHEN d.km <= 2 THEN d.jurisdiction   -- ignore starts far from the network
        END AS jurisdiction,
        CASE
            WHEN s.short_name IS NOT NULL THEN 'station region'
            WHEN d.km <= 2 THEN 'nearest station'
        END AS jurisdiction_method,
        r.start_station_id IS NULL AS is_dockless_start,
        -- End jurisdiction is known only for docked ends; dockless ends stay NULL.
        coalesce(e.jurisdiction = 'DC', false) AS ends_in_dc
    FROM raw_trips r
    LEFT JOIN dim_station s ON r.start_station_id = s.short_name
    LEFT JOIN dim_station e ON r.end_station_id = e.short_name
    LEFT JOIN fallback_points d
        ON s.short_name IS NULL
       AND round(r.start_lat, 3) = d.plat AND round(r.start_lng, 3) = d.plng
)
SELECT
    *,
    CAST(started_at AS DATE) AS ride_date,
    CASE WHEN rideable_type = 'electric_bike' THEN 'E-bike' ELSE 'Classic' END AS bike_type,
    CASE WHEN member_casual = 'member' THEN 'Member' ELSE 'Casual' END AS rider_type,
    CASE WHEN started_at >= TIMESTAMP '2025-08-01' THEN 'New (Aug 2025+)' ELSE 'Old' END AS price_regime
FROM t
WHERE duration_min >= 1          -- drop false starts / re-docks
  AND duration_min <= 24 * 60    -- drop lost or stolen bikes
  AND rideable_type IN ('classic_bike', 'electric_bike');
