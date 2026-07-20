"""
GeoVision AI — Synthetic Satellite Image Generator
-----------------------------------------------------------------
Generates a synthetic multispectral GeoTIFF (blue, green, red, NIR, SWIR
bands) with distinct water/vegetation/urban/bare-soil regions, so you can
test the analysis pipeline without downloading real satellite data.

Usage:
    python3 generate_sample_imagery.py --output sample_before.tif
    python3 generate_sample_imagery.py --output sample_after.tif --deforest
"""

import argparse
import numpy as np

try:
    import rasterio
    from rasterio.transform import from_origin
except ImportError:
    rasterio = None


def generate(width=200, height=200, deforest=False, seed=42):
    rng = np.random.default_rng(seed)

    blue = np.full((height, width), 0.08, dtype=np.float32)
    green = np.full((height, width), 0.10, dtype=np.float32)
    red = np.full((height, width), 0.12, dtype=np.float32)
    nir = np.full((height, width), 0.15, dtype=np.float32)
    swir = np.full((height, width), 0.10, dtype=np.float32)

    # Water region (top-left quadrant): low reflectance in NIR/SWIR, higher in green
    water_slice = (slice(0, height // 3), slice(0, width // 3))
    green[water_slice] = 0.15
    nir[water_slice] = 0.04
    swir[water_slice] = 0.03

    # Dense vegetation (center-right): high NIR, low red
    veg_slice = (slice(height // 4, 3 * height // 4), slice(width // 2, width))
    red[veg_slice] = 0.05
    nir[veg_slice] = 0.45
    if deforest:
        # simulate deforestation in the bottom half of the vegetation block
        deforest_slice = (slice(height // 2, 3 * height // 4), slice(width // 2, width))
        red[deforest_slice] = 0.15
        nir[deforest_slice] = 0.18

    # Built-up / urban (bottom-left): high SWIR relative to NIR
    urban_slice = (slice(2 * height // 3, height), slice(0, width // 2))
    swir[urban_slice] = 0.35
    nir[urban_slice] = 0.20
    red[urban_slice] = 0.22

    # Add realistic noise
    for band in (blue, green, red, nir, swir):
        band += rng.normal(0, 0.01, band.shape).astype(np.float32)
        np.clip(band, 0, 1, out=band)

    stack = np.stack([blue, green, red, nir, swir])  # band order: B,G,R,NIR,SWIR
    return stack


def save_geotiff(path, stack, pixel_size=10):
    if rasterio is None:
        raise ImportError("rasterio is required to save GeoTIFF output")
    count, height, width = stack.shape
    transform = from_origin(0, 0, pixel_size, pixel_size)
    profile = {
        "driver": "GTiff",
        "height": height,
        "width": width,
        "count": count,
        "dtype": "float32",
        "crs": "EPSG:4326",
        "transform": transform,
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(stack)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate synthetic multispectral imagery for GeoVision AI")
    parser.add_argument("--width", type=int, default=200)
    parser.add_argument("--height", type=int, default=200)
    parser.add_argument("--deforest", action="store_true",
                         help="Simulate deforestation (for testing change detection)")
    parser.add_argument("--output", default="sample_image.tif")
    args = parser.parse_args()

    stack = generate(args.width, args.height, args.deforest)
    save_geotiff(args.output, stack)
    print(f"Wrote {stack.shape[0]}-band {args.width}x{args.height} GeoTIFF to {args.output}")
    print("Band order: 1=Blue, 2=Green, 3=Red, 4=NIR, 5=SWIR")
