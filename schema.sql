-- GeoVision AI — Satellite Image Intelligence Schema
-- Requires PostGIS extension: CREATE EXTENSION IF NOT EXISTS postgis;

CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS region_analysis (
    id SERIAL PRIMARY KEY,
    region_id VARCHAR(100) NOT NULL,
    source_image VARCHAR(500),
    mean_ndvi REAL,
    mean_ndwi REAL,
    mean_ndbi REAL,
    vegetation_health VARCHAR(50),
    land_cover_pct JSONB,
    geom GEOMETRY(Polygon, 4326),  -- optional: region boundary, if you have one
    timestamp TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_region_analysis_lookup
    ON region_analysis (region_id, timestamp);

CREATE INDEX IF NOT EXISTS idx_region_analysis_geom
    ON region_analysis USING GIST (geom);

CREATE TABLE IF NOT EXISTS change_events (
    id SERIAL PRIMARY KEY,
    region_id VARCHAR(100) NOT NULL,
    before_date DATE NOT NULL,
    after_date DATE NOT NULL,
    pct_changed REAL,
    pct_increased REAL,
    pct_decreased REAL,
    dominant_event VARCHAR(50),
    timestamp TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_change_events_lookup
    ON change_events (region_id, after_date);

-- Latest analysis snapshot per region (for dashboard quick-lookup)
CREATE OR REPLACE VIEW region_latest AS
SELECT DISTINCT ON (region_id)
    region_id, source_image, mean_ndvi, mean_ndwi, mean_ndbi,
    vegetation_health, land_cover_pct, timestamp
FROM region_analysis
ORDER BY region_id, timestamp DESC;
