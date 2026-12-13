-- Add source identifiers to existing installations before loading GeoPortal data.
ALTER TABLE geo_core.sc401_corridor_zones
    ADD COLUMN IF NOT EXISTS source_feature_id VARCHAR(40),
    ADD COLUMN IF NOT EXISTS source_code VARCHAR(40);

CREATE UNIQUE INDEX IF NOT EXISTS uq_sc401_corridor_source_feature
    ON geo_core.sc401_corridor_zones (source_feature_id)
    WHERE source_feature_id IS NOT NULL;
