"""Get the 15 municipal boundaries from OpenStreetMap through the Nominatim API.

Run once. Saves data/processed/municipalities.geojson (committed to the repo).
"""
import time

import geopandas as gpd
import requests
from shapely.geometry import shape

from common import HEADERS, PROCESSED, UTM, WGS

# name on the map: (search text, expected land area in km2 from StatCan 2021)
MUNIS = {
    "Toronto": ("City of Toronto, Ontario, Canada", 631),
    "Vaughan": ("Vaughan, York Region, Ontario, Canada", 273),
    "Markham": ("Markham, York Region, Ontario, Canada", 210),
    "Richmond Hill": ("Richmond Hill, York Region, Ontario, Canada", 101),
    "Aurora": ("Aurora, York Region, Ontario, Canada", 50),
    "Newmarket": ("Newmarket, York Region, Ontario, Canada", 38),
    "King": ("King, York Region, Ontario, Canada", 333),
    "Whitchurch-Stouffville": ("Whitchurch-Stouffville, York Region, Ontario, Canada", 206),
    "East Gwillimbury": ("East Gwillimbury, York Region, Ontario, Canada", 245),
    "Georgina": ("Georgina, York Region, Ontario, Canada", 288),
    "Bradford West Gwillimbury": ("Bradford West Gwillimbury, Simcoe County, Ontario, Canada", 201),
    "Innisfil": ("Innisfil, Simcoe County, Ontario, Canada", 263),
    "New Tecumseth": ("New Tecumseth, Simcoe County, Ontario, Canada", 274),
    "Adjala-Tosorontio": ("Adjala-Tosorontio, Simcoe County, Ontario, Canada", 372),
    "Essa": ("Essa, Simcoe County, Ontario, Canada", 280),
}

URL = "https://nominatim.openstreetmap.org/search"
rows = []
for muni, (q, expected) in MUNIS.items():
    params = {"q": q, "format": "geojson", "polygon_geojson": 1, "limit": 5, "countrycodes": "ca"}
    r = requests.get(URL, params=params, headers=HEADERS, timeout=60)
    r.raise_for_status()
    feats = [f for f in r.json()["features"]
             if f["geometry"]["type"] in ("Polygon", "MultiPolygon")]
    best = next((f for f in feats if f["properties"].get("category") == "boundary"),
                feats[0] if feats else None)
    if best is None:
        print(f"!! {muni}: no polygon found. Edit its search text and run again.")
        continue
    rows.append({"muni": muni, "display_name": best["properties"]["display_name"],
                 "expected_km2": expected, "geometry": shape(best["geometry"])})
    time.sleep(1.1)  # Nominatim allows 1 request per second

gdf = gpd.GeoDataFrame(rows, crs=WGS)
gdf["area_km2"] = gdf.to_crs(UTM).area / 1e6
for _, row in gdf.iterrows():
    ratio = row.area_km2 / row.expected_km2
    flag = "" if 0.8 <= ratio <= 1.6 else "   <-- CHECK THIS ONE"
    print(f"{row.muni:27s} {row.area_km2:7.0f} km2 (expected ~{row.expected_km2}){flag}")
    print(f"    {row.display_name}")

gdf.to_file(PROCESSED / "municipalities.geojson", driver="GeoJSON")
print(f"\nSaved {len(gdf)} of {len(MUNIS)} municipalities")