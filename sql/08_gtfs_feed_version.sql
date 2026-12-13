-- A stop_id is unique within a feed, not across feed versions.
CREATE TABLE IF NOT EXISTS geo_core.gtfs_feed_versions (
    feed_version VARCHAR(64) PRIMARY KEY,
    is_active    BOOLEAN NOT NULL DEFAULT FALSE,
    loaded_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_gtfs_single_active_feed
    ON geo_core.gtfs_feed_versions (is_active)
    WHERE is_active;

DO $$
DECLARE
    current_pk TEXT;
BEGIN
    SELECT conname INTO current_pk
    FROM pg_constraint
    WHERE conrelid = 'geo_core.transit_stops_gtfs'::regclass
      AND contype = 'p';

    IF current_pk IS NOT NULL THEN
        IF NOT EXISTS (
            SELECT 1
            FROM pg_constraint c
            JOIN pg_attribute a1 ON a1.attrelid = c.conrelid AND a1.attnum = c.conkey[1]
            JOIN pg_attribute a2 ON a2.attrelid = c.conrelid AND a2.attnum = c.conkey[2]
            WHERE c.conrelid = 'geo_core.transit_stops_gtfs'::regclass
              AND c.contype = 'p'
              AND a1.attname = 'feed_version'
              AND a2.attname = 'stop_id'
        ) THEN
            EXECUTE format('ALTER TABLE geo_core.transit_stops_gtfs DROP CONSTRAINT %I', current_pk);
            ALTER TABLE geo_core.transit_stops_gtfs
                ADD CONSTRAINT transit_stops_gtfs_pkey PRIMARY KEY (feed_version, stop_id);
        END IF;
    ELSE
        ALTER TABLE geo_core.transit_stops_gtfs
            ADD CONSTRAINT transit_stops_gtfs_pkey PRIMARY KEY (feed_version, stop_id);
    END IF;
END $$;

DROP VIEW IF EXISTS analytics_eda.vw_eda_by_bairro;
DROP VIEW IF EXISTS analytics_eda.vw_eda_by_buffer_band;

ALTER TABLE geo_core.transit_stops_gtfs
    ALTER COLUMN scheduled_trips_weekday TYPE NUMERIC(12, 2)
    USING scheduled_trips_weekday::numeric(12, 2);
ALTER TABLE analytics_eda.tract_accessibility_summary
    ALTER COLUMN trips_within_500m TYPE NUMERIC(14, 2)
    USING trips_within_500m::numeric(14, 2);
