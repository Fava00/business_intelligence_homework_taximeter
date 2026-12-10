"""Convert the official TLC taxi-zone shapefile to a compact WGS84 GeoJSON."""

import io
import json
import urllib.request
import zipfile
from pathlib import Path

import shapefile
from pyproj import CRS, Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "data/archive/zones/taxi_zones.zip"
OUTPUT = ROOT / "maps/nyc_taxi_zones.geojson"
URL = "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zones.zip"


def round_coords(value):
    if isinstance(value, (list, tuple)):
        return [round_coords(item) for item in value]
    return round(value, 6)


def main():
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    if not ARCHIVE.exists():
        with urllib.request.urlopen(URL, timeout=120) as response:
            data = response.read()
        ARCHIVE.write_bytes(data)
    with zipfile.ZipFile(ARCHIVE) as archive:
        prefix = "taxi_zones/taxi_zones"
        source_crs = CRS.from_wkt(archive.read(prefix + ".prj").decode())
        transformer = Transformer.from_crs(source_crs, "EPSG:4326", always_xy=True)
        reader = shapefile.Reader(shp=io.BytesIO(archive.read(prefix + ".shp")),
                                 shx=io.BytesIO(archive.read(prefix + ".shx")),
                                 dbf=io.BytesIO(archive.read(prefix + ".dbf")))
        features = []
        seen = set()
        for record in reader.iterShapeRecords():
            properties = record.record.as_dict()
            zone_id = int(properties["LocationID"])
            if zone_id in seen:
                raise ValueError(f"Duplicate LocationID: {zone_id}")
            seen.add(zone_id)
            geometry = transform(transformer.transform, shape(record.shape.__geo_interface__))
            geometry = geometry.simplify(0.00005, preserve_topology=True)
            if geometry.is_empty or geometry.geom_type not in ("Polygon", "MultiPolygon") or not geometry.is_valid:
                raise ValueError(f"Invalid or unsupported zone geometry: {zone_id}")
            geo = mapping(geometry)
            rounded = {"type": geo["type"], "coordinates": round_coords(geo["coordinates"])}
            if not shape(rounded).is_valid:
                raise ValueError(f"Invalid geometry after coordinate rounding: {zone_id}")
            features.append({"type": "Feature", "properties": {
                "location_id": str(zone_id), "zone": properties["zone"], "borough": properties["borough"]},
                "geometry": rounded})
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps({"type": "FeatureCollection", "features": features},
                                 ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if OUTPUT.stat().st_size >= 5_000_000:
        raise ValueError("GeoJSON exceeds Metabase's 5 MB limit")
    print(f"Wrote {len(features)} polygons to {OUTPUT} ({OUTPUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
