# Contributing to GeoVision AI

Thanks for your interest in contributing! This project is an educational/
engineering exploration of local, cloud-free satellite image intelligence.

## Getting Started

1. Fork the repository and clone your fork.
2. Install GDAL via your OS package manager (required before installing rasterio):
   ```bash
   brew install gdal        # macOS
   sudo apt-get install gdal-bin libgdal-dev   # Ubuntu/Debian
   ```
3. Install Python dependencies:
   ```bash
   pip3 install -r requirements.txt --break-system-packages
   ```
4. Set up PostgreSQL with the PostGIS extension and run `schema.sql` (see `README.md`).
5. Create a branch for your change:
   ```bash
   git checkout -b feature/your-feature-name
   ```

## Making Changes

- Keep modules focused — the geospatial analysis engine, API, and dashboard
  are intentionally separate files.
- Follow existing code style (PEP 8, descriptive function/variable names).
- Test changes against `generate_sample_imagery.py` output before submitting.

## Submitting a Pull Request

1. Commit your changes with a clear message describing what and why.
2. Push to your fork and open a pull request against `main`.
3. Describe what you changed, why, and how you tested it.
4. Be responsive to review feedback.

## Reporting Issues

Please include:
- Steps to reproduce
- Expected vs actual behavior
- Your OS, Python version, GDAL version, and relevant package versions
- Any error output/logs

## Code of Conduct

By participating, you agree to abide by the project's [Code of Conduct](CODE_OF_CONDUCT.md).
