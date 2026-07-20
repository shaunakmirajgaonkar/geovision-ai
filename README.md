# GeoVision AI — Satellite Image Intelligence Platform

100% local, no cloud Earth-observation APIs. Land use/land cover classification,
vegetation health (NDVI), change detection, and a live analytics dashboard.

## Setup

**GDAL is a system dependency** rasterio wraps — install it first via your OS
package manager:

```bash
# macOS
brew install gdal

# Ubuntu/Debian
sudo apt-get install gdal-bin libgdal-dev
```

Then install Python dependencies:

```bash
pip3 install -r requirements.txt --break-system-packages
```

1. Create the database (PostGIS extension required):
```bash
createdb geovision
psql -d geovision -f schema.sql
```
If PostGIS isn't installed: `brew install postgis` (macOS) or
`sudo apt-get install postgresql-14-postgis-3` (Ubuntu, adjust version).

2. Set environment variables:
```bash
export DB_HOST=localhost
export DB_PORT=5432
export DB_NAME=geovision
export DB_USER=$(whoami)
export DB_PASSWORD=""
```

## 1. Generate sample imagery (no real satellite data needed)

```bash
python3 generate_sample_imagery.py --output sample_before.tif
python3 generate_sample_imagery.py --output sample_after.tif --deforest
```

Creates synthetic 5-band GeoTIFFs (Blue, Green, Red, NIR, SWIR — Sentinel-2-like
band order) with distinct water, vegetation, urban, and bare-soil regions.
`--deforest` clears part of the vegetation region in the "after" image, so
change detection has something real to catch.

## 2. Analyze a single image

```bash
python3 geo_intelligence.py analyze --image sample_before.tif --region-id region_1
```

Prints mean NDVI/NDWI/NDBI, land-cover class percentages, and vegetation
health status. Logs the result to PostgreSQL.

If your imagery has a different band order than Blue/Green/Red/NIR/SWIR,
pass `--red-band`, `--nir-band`, `--green-band` to match your source
(defaults assume Sentinel-2 surface reflectance ordering).

## 3. Detect change between two dates

```bash
python3 geo_intelligence.py change \
  --before sample_before.tif --after sample_after.tif \
  --region-id region_1 --before-date 2026-01-01 --after-date 2026-07-01
```

Compares NDVI/NDWI between the two images and classifies the dominant event
(vegetation loss/gain, water increase/decrease). Both images must be
co-registered (same pixel grid/extent) — reproject/resample first if they
aren't.

## 4. API

```bash
uvicorn api:app --reload --port 8002
```

- `GET /regions/latest` — latest analysis snapshot per region
- `GET /region/{region_id}/history?since_days=90` — NDVI/NDWI/NDBI history
- `GET /region/{region_id}/changes?since_days=90` — detected change events
- `GET /changes/recent?limit=20` — most recent changes across all regions

## 5. Dashboard

```bash
streamlit run dashboard.py
```

Shows per-region vegetation health cards, land-cover breakdown, NDVI/NDWI/NDBI
history charts, and detected change events. Requires the API to be running.

## Notes

- Land cover classification is spectral-index-based (NDVI/NDWI/NDBI
  thresholds) — works immediately with zero training data. An unsupervised
  KMeans clustering option (`classify_lulc_unsupervised`) is also included
  for exploratory segmentation when you don't yet have labeled classes.
- Change detection uses image differencing and works only on co-registered
  rasters (same extent, resolution, and CRS) — reproject mismatched imagery
  before comparing.
- NDVI and NDWI are not independent (both depend on the NIR band), so change
  classification prioritizes whichever index shifted by the larger relative
  magnitude per pixel, to avoid mislabeling vegetation loss as flooding or
  vice versa.
- Real satellite imagery (Sentinel-2, Landsat) can be downloaded for free from
  Copernicus Open Access Hub or USGS EarthExplorer and fed directly into
  `analyze`/`change` — just verify the band order matches your `--red-band`
  etc. arguments.
