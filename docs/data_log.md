# Data log

Every dataset used by the project is recorded here: where it came from, when
it was downloaded, which version, and which filters were applied. Raw files
live in `data/raw/` (git-ignored) and are never edited.

Entry template:

```
### <dataset name>
- Source / URL:
- Downloaded on (YYYY-MM-DD), by:
- Version / product / collection:
- Spatial and temporal extent:
- Files (under data/raw/):
- Manual steps (requests, logins, forms):
- Filters applied (and point/feature counts before -> after):
- Licence / attribution requirement:
- Processing script / command:
```

## Fire detections (NASA FIRMS)

## Fire detections, secondary (Kaggle Türkiye dataset)

## Land cover (CORINE Land Cover)

## Elevation (Copernicus DEM / SRTM)

## Road network (OpenStreetMap via osmnx)

## Administrative boundaries (OSM / GADM)

## Existing helibases and lookout towers (OGM, public sources)

## Synthetic instances
Generated, not downloaded: `python -m wfo.data.synthetic --config configs/synthetic.yaml --instance all`.
Parameters and seeds are in `configs/synthetic.yaml`; each `.npz` stores its
generating parameters in `meta`.
