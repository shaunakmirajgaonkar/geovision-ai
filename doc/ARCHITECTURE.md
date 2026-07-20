# Architecture

GeoVision AI is composed of three independent, loosely-coupled components:

```
[Satellite GeoTIFFs] --> geo_intelligence.py --> PostgreSQL/PostGIS --> api.py --> dashboard.py
```

## Components

### 1. `geo_intelligence.py`
- Raster I/O helpers (`load_raster`, `save_raster`) built on rasterio/GDAL.
- Spectral index computation: NDVI (vegetation), NDWI (water), NDBI (built-up).
- `classify_lulc_rule_based` — threshold-based land cover classification,
  explainable and works with zero training data.
- `classify_lulc_unsupervised` — optional KMeans clustering for exploratory
  segmentation when labeled classes aren't available yet.
- `detect_change` / `classify_change_type` — image differencing between two
  time-stamped rasters, with magnitude-based event classification (vegetation
  loss/gain, water increase/decrease) that avoids NDVI/NDWI cross-contamination.
- `MachineMonitor`-equivalent orchestration via `analyze_single_image` and
  `analyze_change`, which log results to PostgreSQL.

### 2. `api.py`
- FastAPI service exposing read endpoints over the PostgreSQL data: region
  health snapshots, history, and detected change events.
- Decouples the dashboard (or any other client) from direct DB access.

### 3. `dashboard.py`
- Streamlit app that polls the API and renders per-region health cards, land
  cover breakdown charts, NDVI/NDWI/NDBI history, and detected change events.

## Data Flow

1. `geo_intelligence.py` analyzes GeoTIFF imagery (from `generate_sample_imagery.py`
   for testing, or real Sentinel-2/Landsat data) and writes results directly
   to PostgreSQL.
2. The API reads from PostgreSQL and serves aggregated views.
3. The dashboard polls the API on a refresh interval and renders the UI.

This separation means each piece can be swapped independently — e.g. replacing
the rule-based classifier with a trained deep learning model, or adding new
spectral indices, without touching the API or dashboard.
