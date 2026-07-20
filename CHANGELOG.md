# Changelog

All notable changes to this project will be documented in this file.

## [1.0.1] - 2026-07-20
### Fixed
- CLI parameter name mismatch (`threshold` vs `ndvi_threshold`) that crashed
  the `change` command.
- Change classification mislabeling: since NDVI and NDWI both depend on the
  NIR band, a large vegetation-loss event could shift NDWI enough to be
  misclassified as flooding. Fixed by classifying each pixel by whichever
  index changed with the larger relative magnitude.
- DB logging crash caused by unconverted numpy types (`np.float64`) leaking
  into raw SQL inserts for change events.
- Region-ID mismatch between land cover snapshots (`<id>_before`/`<id>_after`)
  and change events (plain `<id>`) that caused the dashboard's region picker
  and change-event view to never show data together. Change detection now
  also logs a snapshot under the plain region ID.

## [1.0.0] - 2026-07-20
### Added
- Geospatial intelligence engine (`geo_intelligence.py`): spectral index
  computation (NDVI/NDWI/NDBI), rule-based land cover classification,
  optional unsupervised KMeans segmentation, and change detection between
  two time-stamped images.
- Synthetic multispectral imagery generator (`generate_sample_imagery.py`)
  for testing without real satellite data.
- PostgreSQL/PostGIS schema (`schema.sql`) for region analysis and change events.
- FastAPI service (`api.py`) exposing region health, history, and change endpoints.
- Streamlit dashboard (`dashboard.py`) for live geospatial monitoring.
- Initial README with setup instructions.
