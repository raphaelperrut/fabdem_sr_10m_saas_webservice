# Sentinel-2 fake fixtures

This folder contains deterministic tiny Sentinel-2 band fixtures for CI and local tests.
They are not real satellite scenes. They only encode aligned grid metadata and small
surface-reflectance-like integer arrays for the fake provider.

## Grid contract

All band fixtures use the same grid:

- CRS: `EPSG:31983`
- Transform: `[10, 0, 500000, 0, -10, 7500000]`
- Width: `4`
- Height: `4`
- Resolution: `10 m`
- Unit: `surface_reflectance`
- Scale factor: `0.0001`

## Bands

- `B02.json`: Sentinel-2 blue band.
- `B03.json`: Sentinel-2 green band.
- `B04.json`: Sentinel-2 red band.
- `B08.json`: Sentinel-2 near infrared band.
