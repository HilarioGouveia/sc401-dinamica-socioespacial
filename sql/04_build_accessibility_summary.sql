-- ============================================================================
-- Script: 04_build_accessibility_summary.sql
-- Descrição: Consolida indicadores exploratórios (AEDE) por setor censitário
--            no SRID EPSG:31982 (SIRGAS 2000 / UTM zone 22S) para o recorte
--            do corredor da SC-401.
-- ============================================================================

INSERT INTO analytics_eda.tract_accessibility_summary (
    cd_setor,
    dist_sc401_m,
    stops_within_500m,
    trips_within_500m,
    pop_density_km2,
    updated_at
)
WITH sc401_geom AS (
    SELECT ST_UnaryUnion(ST_Collect(geom)) AS geom
    FROM geo_core.sc401_corridor_zones
),
active_feed AS (
    SELECT feed_version FROM geo_core.gtfs_feed_versions WHERE is_active LIMIT 1
),
tract_metrics AS (
    SELECT
        c.cd_setor,
        CASE
            -- Distance is from an interior representative point of each tract
            -- to the municipal road-corridor polygon, not to a road centerline.
            WHEN s.geom IS NOT NULL THEN ROUND(ST_Distance(ST_PointOnSurface(c.geom), s.geom)::numeric, 2)
            ELSE NULL
        END AS dist_sc401_m,
        CASE WHEN EXISTS (SELECT 1 FROM geo_core.transit_stops_gtfs g JOIN active_feed f USING (feed_version)) THEN COALESCE((
            SELECT COUNT(*)
            FROM geo_core.transit_stops_gtfs g JOIN active_feed f USING (feed_version)
            WHERE ST_DWithin(c.geom, g.geom, 500.0)
        ), 0)::integer ELSE NULL END AS stops_within_500m,
        CASE WHEN EXISTS (
            SELECT 1 FROM geo_core.transit_stops_gtfs g
            JOIN active_feed f USING (feed_version)
            WHERE g.scheduled_trips_weekday IS NOT NULL
        ) THEN COALESCE((
            SELECT SUM(COALESCE(g.scheduled_trips_weekday, 0))
            FROM geo_core.transit_stops_gtfs g JOIN active_feed f USING (feed_version)
            WHERE ST_DWithin(c.geom, g.geom, 500.0)
        ), 0)::integer ELSE NULL END AS trips_within_500m,
        CASE
            WHEN c.area_km2 IS NOT NULL AND c.area_km2 > 0 AND c.pop_total IS NOT NULL
                THEN ROUND((c.pop_total::numeric / c.area_km2), 2)
            ELSE NULL
        END AS pop_density_km2
    FROM geo_core.census_tracts_2022 c
    LEFT JOIN sc401_geom s ON TRUE
)
SELECT
    cd_setor,
    dist_sc401_m,
    stops_within_500m,
    trips_within_500m,
    pop_density_km2,
    NOW() AS updated_at
FROM tract_metrics
ON CONFLICT (cd_setor) DO UPDATE SET
    dist_sc401_m = EXCLUDED.dist_sc401_m,
    stops_within_500m = EXCLUDED.stops_within_500m,
    trips_within_500m = EXCLUDED.trips_within_500m,
    pop_density_km2 = EXCLUDED.pop_density_km2,
    updated_at = NOW();
