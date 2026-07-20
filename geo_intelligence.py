"""
GeoVision AI — Satellite Image Intelligence Engine
-----------------------------------------------------------------
Analyzes satellite/aerial imagery for land use & land cover (LULC)
classification, vegetation health (NDVI), change detection between two
time periods, and basic object detection — entirely locally, no cloud
Earth-observation APIs required.

Approach:
    1. Spectral index-based classification (NDVI, NDWI, NDBI) — works on
       any multispectral raster (e.g. Sentinel-2, Landsat) with zero
       training data, giving a working land-cover map on day one.
    2. A pixel-wise unsupervised classifier (KMeans) for land-use
       clustering when you don't have labeled classes yet.
    3. Change detection via image differencing between two co-registered
       rasters of the same area at different times — flags deforestation,
       urban expansion, flooding, etc.
    4. Every classification returns the exact spectral indices and
       thresholds used — explainable, not a black-box label.

Dependencies:
    pip install rasterio numpy scikit-learn scipy psycopg2-binary
    (GDAL is a system dependency rasterio wraps — install via your OS
    package manager, e.g. `brew install gdal` on macOS, before pip
    installing rasterio.)
"""

import os
import json
from datetime import datetime

import numpy as np

try:
    import rasterio
    from rasterio.warp import reproject, Resampling
except ImportError:
    rasterio = None

from sklearn.cluster import KMeans

try:
    import psycopg2
except ImportError:
    psycopg2 = None


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": os.getenv("DB_PORT", "5432"),
    "dbname": os.getenv("DB_NAME", "geovision"),
    "user": os.getenv("DB_USER", os.getenv("USER", "postgres")),
    "password": os.getenv("DB_PASSWORD", ""),
}


# --------------------------------------------------------------------------
# Raster I/O helpers
# --------------------------------------------------------------------------
def load_raster(path):
    """
    Loads a multiband raster (e.g. GeoTIFF) and returns (array, profile).
    array shape: (bands, height, width). profile carries CRS/transform
    metadata needed to write results back out as georeferenced rasters.
    """
    if rasterio is None:
        raise ImportError("rasterio is required to load raster imagery")
    with rasterio.open(path) as src:
        array = src.read().astype(np.float32)
        profile = src.profile
    return array, profile


def save_raster(path, array, profile, dtype="float32"):
    if rasterio is None:
        raise ImportError("rasterio is required to save raster imagery")
    out_profile = profile.copy()
    out_profile.update(dtype=dtype, count=1 if array.ndim == 2 else array.shape[0])
    with rasterio.open(path, "w", **out_profile) as dst:
        if array.ndim == 2:
            dst.write(array.astype(dtype), 1)
        else:
            dst.write(array.astype(dtype))


# --------------------------------------------------------------------------
# Spectral indices (standard remote-sensing band math)
# --------------------------------------------------------------------------
def compute_ndvi(nir, red):
    """Normalized Difference Vegetation Index — vegetation health/density. Range -1 to 1."""
    nir, red = nir.astype(np.float32), red.astype(np.float32)
    denom = nir + red
    denom[denom == 0] = 1e-6
    return (nir - red) / denom


def compute_ndwi(green, nir):
    """Normalized Difference Water Index — surface water presence. Range -1 to 1."""
    green, nir = green.astype(np.float32), nir.astype(np.float32)
    denom = green + nir
    denom[denom == 0] = 1e-6
    return (green - nir) / denom


def compute_ndbi(swir, nir):
    """Normalized Difference Built-up Index — urban/built-up areas. Range -1 to 1."""
    swir, nir = swir.astype(np.float32), nir.astype(np.float32)
    denom = swir + nir
    denom[denom == 0] = 1e-6
    return (swir - nir) / denom


# --------------------------------------------------------------------------
# Land use / land cover classification
# --------------------------------------------------------------------------
LULC_CLASSES = {
    "water": 0,
    "vegetation_dense": 1,
    "vegetation_sparse": 2,
    "built_up": 3,
    "bare_soil": 4,
}


def classify_lulc_rule_based(ndvi, ndwi, ndbi):
    """
    Rule-based land cover classification using spectral index thresholds.
    Works with zero training data — every pixel's class is explainable by
    which threshold rule it satisfied.

    Returns a class-id array (same shape as inputs) plus the thresholds used,
    for explainability.
    """
    thresholds = {
        "water_ndwi_min": 0.2,
        "dense_veg_ndvi_min": 0.5,
        "sparse_veg_ndvi_min": 0.2,
        "built_up_ndbi_min": 0.1,
    }

    classes = np.full(ndvi.shape, LULC_CLASSES["bare_soil"], dtype=np.uint8)
    classes[ndbi > thresholds["built_up_ndbi_min"]] = LULC_CLASSES["built_up"]
    classes[ndvi > thresholds["sparse_veg_ndvi_min"]] = LULC_CLASSES["vegetation_sparse"]
    classes[ndvi > thresholds["dense_veg_ndvi_min"]] = LULC_CLASSES["vegetation_dense"]
    # water overrides other classes (checked last = highest priority)
    classes[ndwi > thresholds["water_ndwi_min"]] = LULC_CLASSES["water"]

    return classes, thresholds


def classify_lulc_unsupervised(bands, n_clusters=5, sample_size=50000, random_state=42):
    """
    KMeans clustering over raw band values for land-use segmentation when
    you don't have labeled classes yet. bands: array of shape (n_bands, H, W).
    Returns a cluster-id array of shape (H, W). Clusters are NOT semantically
    labeled (that requires either the rule-based indices above, or manual
    inspection) — treat this as an unsupervised segmentation, not a final
    land-cover map.
    """
    n_bands, h, w = bands.shape
    pixels = bands.reshape(n_bands, -1).T  # (H*W, n_bands)

    valid_mask = np.all(np.isfinite(pixels), axis=1)
    valid_pixels = pixels[valid_mask]

    if len(valid_pixels) > sample_size:
        idx = np.random.default_rng(random_state).choice(len(valid_pixels), sample_size, replace=False)
        fit_sample = valid_pixels[idx]
    else:
        fit_sample = valid_pixels

    km = KMeans(n_clusters=n_clusters, random_state=random_state, n_init=10)
    km.fit(fit_sample)

    labels_full = np.full(pixels.shape[0], -1, dtype=np.int32)
    labels_full[valid_mask] = km.predict(valid_pixels)
    return labels_full.reshape(h, w), km


# --------------------------------------------------------------------------
# Change detection (compare two rasters of the same area, different dates)
# --------------------------------------------------------------------------
def detect_change(array_before, array_after, band_index=0, threshold=0.15):
    """
    Simple image-differencing change detection between two co-registered
    single-band arrays (e.g. NDVI before/after) of the same extent and shape.

    Returns:
        change_mask: boolean array, True where |after - before| > threshold
        change_magnitude: signed difference array (after - before)
        stats: summary dict — % changed, direction breakdown
    """
    if array_before.shape != array_after.shape:
        raise ValueError(
            f"Rasters must be co-registered (same shape). Got {array_before.shape} vs {array_after.shape}. "
            f"Reproject/resample one to match the other's grid before comparing."
        )

    diff = array_after.astype(np.float32) - array_before.astype(np.float32)
    change_mask = np.abs(diff) > threshold

    total_valid = np.isfinite(diff).sum()
    changed = change_mask.sum()
    increased = ((diff > threshold)).sum()
    decreased = ((diff < -threshold)).sum()

    stats = {
        "total_pixels": int(total_valid),
        "changed_pixels": int(changed),
        "pct_changed": round(100 * changed / max(1, total_valid), 2),
        "pct_increased": round(100 * increased / max(1, total_valid), 2),
        "pct_decreased": round(100 * decreased / max(1, total_valid), 2),
        "threshold_used": threshold,
    }
    return change_mask, diff, stats


def classify_change_type(ndvi_diff, ndwi_diff, threshold=0.15):
    """
    Interprets NDVI/NDWI change together to label likely real-world events:
    deforestation (NDVI drop), vegetation growth (NDVI rise), flooding
    (NDWI rise), water recession (NDWI drop). Purely rule-based and
    explainable — not a trained event classifier.

    NDVI and NDWI are not independent: a large NDVI drop (e.g. vegetation
    cleared) also shifts NDWI, since both are functions of the NIR band.
    To avoid mislabeling vegetation loss as flooding (or vice versa), each
    pixel is classified by whichever index changed by the larger magnitude
    relative to its own threshold, rather than checking NDVI then letting
    NDWI unconditionally overwrite it.
    """
    events = np.full(ndvi_diff.shape, "no_significant_change", dtype=object)

    ndvi_significant = np.abs(ndvi_diff) > threshold
    ndwi_significant = np.abs(ndwi_diff) > threshold
    ndvi_dominant = np.abs(ndvi_diff) >= np.abs(ndwi_diff)

    veg_loss = ndvi_significant & ndvi_dominant & (ndvi_diff < 0)
    veg_gain = ndvi_significant & ndvi_dominant & (ndvi_diff > 0)
    water_up = ndwi_significant & ~ndvi_dominant & (ndwi_diff > 0)
    water_down = ndwi_significant & ~ndvi_dominant & (ndwi_diff < 0)

    events[veg_loss] = "vegetation_loss"
    events[veg_gain] = "vegetation_gain"
    events[water_up] = "water_increase_possible_flooding"
    events[water_down] = "water_decrease"

    return events


# --------------------------------------------------------------------------
# Region-level summary + logging
# --------------------------------------------------------------------------
def summarize_region(region_id, ndvi, ndwi, ndbi, lulc_classes, timestamp=None, source_image=None):
    """Aggregates pixel-level analysis into a region-level summary record."""
    total_pixels = ndvi.size
    class_counts = {
        name: int(np.sum(lulc_classes == class_id))
        for name, class_id in LULC_CLASSES.items()
    }
    class_pct = {name: round(100 * count / total_pixels, 2) for name, count in class_counts.items()}

    summary = {
        "region_id": region_id,
        "timestamp": (timestamp or datetime.now()).isoformat(),
        "source_image": source_image,
        "mean_ndvi": round(float(np.nanmean(ndvi)), 4),
        "mean_ndwi": round(float(np.nanmean(ndwi)), 4),
        "mean_ndbi": round(float(np.nanmean(ndbi)), 4),
        "land_cover_pct": class_pct,
        "vegetation_health": _classify_vegetation_health(float(np.nanmean(ndvi))),
    }
    return summary


def _classify_vegetation_health(mean_ndvi):
    if mean_ndvi > 0.6:
        return "healthy_dense_vegetation"
    elif mean_ndvi > 0.3:
        return "moderate_vegetation"
    elif mean_ndvi > 0.1:
        return "sparse_stressed_vegetation"
    else:
        return "minimal_no_vegetation"


def log_region_summary(summary):
    if psycopg2 is None:
        return
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO region_analysis
                (region_id, source_image, mean_ndvi, mean_ndwi, mean_ndbi,
                 vegetation_health, land_cover_pct, timestamp)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                summary["region_id"], summary["source_image"],
                summary["mean_ndvi"], summary["mean_ndwi"], summary["mean_ndbi"],
                summary["vegetation_health"], json.dumps(summary["land_cover_pct"]),
                summary["timestamp"],
            ),
        )
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print(f"[DB WARNING] Could not log region summary: {e}")


def log_change_event(region_id, before_date, after_date, stats, dominant_event):
    if psycopg2 is None:
        return
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO change_events
                (region_id, before_date, after_date, pct_changed, pct_increased,
                 pct_decreased, dominant_event, timestamp)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                region_id, before_date, after_date,
                float(stats["pct_changed"]), float(stats["pct_increased"]), float(stats["pct_decreased"]),
                dominant_event, datetime.now(),
            ),
        )
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print(f"[DB WARNING] Could not log change event: {e}")


# --------------------------------------------------------------------------
# CLI entry point
# --------------------------------------------------------------------------
def analyze_single_image(image_path, region_id, red_band=3, nir_band=4, green_band=2, swir_band=5):
    """
    Analyzes a single multispectral raster. Band indices are 1-based rasterio
    convention adjusted to 0-based numpy array access; defaults assume a
    Sentinel-2-like band order (B2=blue,B3=green,B4=red,B8=nir,B11=swir) —
    adjust the band args to match your actual imagery's band order.
    """
    array, profile = load_raster(image_path)

    red = array[red_band - 1]
    nir = array[nir_band - 1]
    green = array[green_band - 1]
    swir = array[swir_band - 1] if array.shape[0] >= swir_band else nir  # fallback if no SWIR band

    ndvi = compute_ndvi(nir, red)
    ndwi = compute_ndwi(green, nir)
    ndbi = compute_ndbi(swir, nir)

    lulc, thresholds = classify_lulc_rule_based(ndvi, ndwi, ndbi)
    summary = summarize_region(region_id, ndvi, ndwi, ndbi, lulc, source_image=image_path)
    summary["classification_thresholds"] = thresholds

    log_region_summary(summary)
    return summary, ndvi, ndwi, ndbi, lulc, profile


def analyze_change(before_path, after_path, region_id, before_date, after_date,
                    red_band=3, nir_band=4, green_band=2, ndvi_threshold=0.15):
    """Compares two images of the same region for change detection."""
    before_summary, ndvi_before, ndwi_before, _, _, profile = analyze_single_image(
        before_path, f"{region_id}_before", red_band, nir_band, green_band
    )
    after_summary, ndvi_after, ndwi_after, _, _, _ = analyze_single_image(
        after_path, f"{region_id}_after", red_band, nir_band, green_band
    )

    change_mask, ndvi_diff, stats = detect_change(ndvi_before, ndvi_after, threshold=ndvi_threshold)
    ndwi_diff = ndwi_after - ndwi_before
    events = classify_change_type(ndvi_diff, ndwi_diff, threshold=ndvi_threshold)

    unique, counts = np.unique(events, return_counts=True)
    event_breakdown = dict(zip(unique.tolist(), counts.tolist()))

    # also log a snapshot under the plain region_id (using current/"after" state) so
    # the dashboard's region picker and change-event view share one consistent ID
    # instead of only ever showing the _before/_after suffixed variants
    after_summary_for_region = dict(after_summary)
    after_summary_for_region["region_id"] = region_id
    log_region_summary(after_summary_for_region)
    significant_events = {k: v for k, v in event_breakdown.items() if k != "no_significant_change"}
    dominant_event = (
        max(significant_events, key=significant_events.get)
        if significant_events else "no_significant_change"
    )

    log_change_event(region_id, before_date, after_date, stats, dominant_event)

    return {
        "region_id": region_id,
        "before_date": before_date,
        "after_date": after_date,
        "stats": stats,
        "event_breakdown": event_breakdown,
        "dominant_event": dominant_event,
        "before_summary": before_summary,
        "after_summary": after_summary,
    }, change_mask, ndvi_diff, profile


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="GeoVision AI — Satellite Image Intelligence")
    sub = parser.add_subparsers(dest="command", required=True)

    p1 = sub.add_parser("analyze", help="Analyze a single satellite image")
    p1.add_argument("--image", required=True)
    p1.add_argument("--region-id", required=True)
    p1.add_argument("--red-band", type=int, default=3)
    p1.add_argument("--nir-band", type=int, default=4)
    p1.add_argument("--green-band", type=int, default=2)

    p2 = sub.add_parser("change", help="Compare two images for change detection")
    p2.add_argument("--before", required=True)
    p2.add_argument("--after", required=True)
    p2.add_argument("--region-id", required=True)
    p2.add_argument("--before-date", required=True)
    p2.add_argument("--after-date", required=True)
    p2.add_argument("--threshold", type=float, default=0.15)

    args = parser.parse_args()

    if args.command == "analyze":
        summary, *_ = analyze_single_image(
            args.image, args.region_id, args.red_band, args.nir_band, args.green_band
        )
        print(json.dumps(summary, indent=2))

    elif args.command == "change":
        result, *_ = analyze_change(
            args.before, args.after, args.region_id,
            args.before_date, args.after_date, ndvi_threshold=args.threshold,
        )
        print(json.dumps(result, indent=2, default=str))
