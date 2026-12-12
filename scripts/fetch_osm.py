"""Pull diamonds, toilets and candidate areas (parks, schools, rec grounds) from Overpass.

Saves to data/processed/:
  osm_diamonds.geojson   every leisure=pitch with sport baseball/softball
  osm_toilets.geojson    amenity=toilets
  candidate_areas.geojson parks, recreation grounds, schools and all pitches (for park names,
                          negatives and the ML search area)
"""
import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, Polygon, box

from common import PROCESSED, WGS, overpass

muni = gpd.read_file(PROCESSED / "municipalities.geojson")
w, s, e, n = muni.total_bounds
BBOX = f"{s:.4f},{w:.4f},{n:.4f},{e:.4f}"  # Overpass wants south,west,north,east


def centre(el):
    if el["type"] == "node":
        return Point(el["lon"], el["lat"])
    c = el.get("center")
    return Point(c["lon"], c["lat"]) if c else None


def diamond_type(sport):
    sport = (sport or "").lower()
    b, s = "baseball" in sport, "softball" in sport
    if b and s:
        return "baseball/softball"
    return "baseball" if b else "softball" if s else "unknown"


# ---------- 1. Diamonds ----------
print("Querying diamonds...")
q = f"""[out:json][timeout:300];
nwr["leisure"="pitch"]["sport"~"baseball|softball"]({BBOX});
out center tags;"""
rows = []
for el in overpass(q)["elements"]:
    t = el.get("tags", {})
    pt = centre(el)
    if pt is None:
        continue
    rows.append({
        "osm_id": f"{el['type']}/{el['id']}",
        "name": t.get("name", ""),
        "sport": t.get("sport", ""),
        "type": diamond_type(t.get("sport")),
        "lit": t.get("lit", ""),
        "surface": t.get("surface", ""),
        "access": t.get("access", ""),
        "geometry": pt,
    })
d = gpd.GeoDataFrame(rows, crs=WGS)
d = gpd.sjoin(d, muni[["muni", "geometry"]], predicate="within").drop(columns="index_right")
d.to_file(PROCESSED / "osm_diamonds.geojson", driver="GeoJSON")
print(f"  {len(d)} diamonds inside the 15 municipalities")
print(d.groupby("muni").size().sort_values(ascending=False).to_string())

# ---------- 2. Toilets ----------
print("Querying toilets...")
q = f"""[out:json][timeout:300];
nwr["amenity"="toilets"]({BBOX});
out center tags;"""
rows = []
for el in overpass(q)["elements"]:
    pt = centre(el)
    if pt is not None:
        t = el.get("tags", {})
        rows.append({"osm_id": f"{el['type']}/{el['id']}", "access": t.get("access", ""),
                     "geometry": pt})
toilets = gpd.GeoDataFrame(rows, crs=WGS)
toilets = toilets[~toilets["access"].isin(["private", "no", "customers"])]
toilets.to_file(PROCESSED / "osm_toilets.geojson", driver="GeoJSON")
print(f"  {len(toilets)} public toilets")

# ---------- 3. Candidate areas ----------
print("Querying parks, schools and pitches (this one is big, give it a few minutes)...")
q_ways = f"""[out:json][timeout:600];
(
  way["leisure"~"^(park|recreation_ground|pitch)$"]({BBOX});
  way["landuse"="recreation_ground"]({BBOX});
  way["amenity"~"^(school|college|university)$"]({BBOX});
);
out geom tags;"""
q_rels = f"""[out:json][timeout:600];
(
  relation["leisure"~"^(park|recreation_ground)$"]({BBOX});
  relation["amenity"~"^(school|college|university)$"]({BBOX});
);
out bb tags;"""


def area_type(t):
    return t.get("leisure") or t.get("amenity") or t.get("landuse") or "other"


rows = []
for el in overpass(q_ways)["elements"]:
    g = el.get("geometry", [])
    coords = [(p["lon"], p["lat"]) for p in g]
    if len(coords) < 4 or coords[0] != coords[-1]:
        continue
    t = el.get("tags", {})
    rows.append({"osm_id": f"way/{el['id']}", "area_type": area_type(t), "name": t.get("name", ""),
                 "sport": t.get("sport", ""), "from_bbox": False, "geometry": Polygon(coords)})
for el in overpass(q_rels)["elements"]:
    b = el.get("bounds")
    if not b:
        continue
    t = el.get("tags", {})
    rows.append({"osm_id": f"relation/{el['id']}", "area_type": area_type(t),
                 "name": t.get("name", ""), "sport": "", "from_bbox": True,
                 "geometry": box(b["minlon"], b["minlat"], b["maxlon"], b["maxlat"])})
areas = gpd.GeoDataFrame(rows, crs=WGS)
areas = areas[areas.is_valid]
areas = gpd.sjoin(areas, muni[["muni", "geometry"]], predicate="intersects")
areas = areas.drop(columns="index_right").drop_duplicates("osm_id")
areas.to_file(PROCESSED / "candidate_areas.geojson", driver="GeoJSON")
print(f"  {len(areas)} candidate areas")
print(areas["area_type"].value_counts().to_string())