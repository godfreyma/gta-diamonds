"""Merge OSM, city data and model detections into one dataset for the web map.

Writes docs/data/diamonds.geojson and docs/data/summary.json.
Also adds booking links and cost estimates (costs.py, data/booking.csv, data/fees.csv).
Model detections are added only if data/processed/ml_confirmed.geojson exists (Phase 5).
"""
import json
from datetime import date

import geopandas as gpd
import pandas as pd

from common import DOCS_DATA, PROCESSED, UTM, WGS
try:
    from costs import add_booking_and_cost
except ModuleNotFoundError:  # costs.py is added in Phase 7
    add_booking_and_cost = None

MATCH_CITY_M = 250    # a city park point counts as "already in OSM" if an OSM diamond is this close
MATCH_ODRSF_M = 150
WASHROOM_M = 250      # "washroom nearby" means a public toilet within this distance


def read(name):
    p = PROCESSED / name
    return gpd.read_file(p).to_crs(UTM) if p.exists() else None


muni = read("municipalities.geojson")
osm = read("osm_diamonds.geojson")
areas = read("candidate_areas.geojson")
city = read("toronto_diamond_parks.geojson")
odrsf = read("odrsf_diamonds.geojson")
ml = read("ml_confirmed.geojson")
toilets = pd.concat([g[["geometry"]] for g in (read("osm_toilets.geojson"),
                                                read("toronto_washrooms.geojson")) if g is not None])
toilets = gpd.GeoDataFrame(toilets, crs=UTM)

# ---------- OSM diamonds: add park name ----------
parks = areas[areas["area_type"].isin(["park", "recreation_ground", "school", "college", "university"])]
parks = parks[parks["name"].fillna("") != ""].copy()
parks["a"] = parks.area
j = gpd.sjoin(osm[["osm_id", "geometry"]], parks[["name", "a", "geometry"]], predicate="within")
park_name = j.sort_values("a").drop_duplicates("osm_id").set_index("osm_id")["name"]
osm["park"] = osm["osm_id"].map(park_name).fillna("")
osm = osm.assign(id=osm["osm_id"], source="osm", source_detail="OpenStreetMap", confidence=None)


def unmatched(points, ref, dist):
    """Rows of points with no ref feature within dist metres."""
    if points is None or len(points) == 0:
        return points
    near = gpd.sjoin_nearest(points, ref[["geometry"]], max_distance=dist, how="left")
    hit = near.index[near["index_right"].notna()].unique()
    return points.drop(index=hit)


# ---------- City data: add parks that OSM is missing ----------
extra = []
if city is not None:
    osm["in_city_list"] = False
    near = gpd.sjoin_nearest(osm[["geometry"]], city[["geometry"]], max_distance=MATCH_CITY_M)
    osm.loc[near.index.unique(), "in_city_list"] = True
    c = unmatched(city, osm, MATCH_CITY_M)
    if ml is not None and len(ml):
        c = unmatched(c, ml, MATCH_CITY_M)  # the model found the exact spot, use that instead
    extra.append(c.assign(id="city/" + c["city_id"].astype(str), park=c["name"], name="",
                          type="unknown", lit="", source="city",
                          source_detail="City of Toronto parks list (park location, approximate)"))
if odrsf is not None and len(odrsf):
    o = unmatched(odrsf, osm, MATCH_ODRSF_M)
    if city is not None:
        o = unmatched(o, city, MATCH_ODRSF_M)
    if ml is not None and len(ml):
        o = unmatched(o, ml, MATCH_ODRSF_M)
    o = o.reset_index(drop=True)
    extra.append(o.assign(id="odrsf/" + o.index.astype(str), park=o["name"], name="",
                          type="unknown", lit="", source="city", source_detail="StatCan ODRSF"))
if ml is not None and len(ml):
    extra.append(ml.assign(park=ml.get("park", ""), name="", type=ml.get("type", "unknown"),
                           lit="", source="model", source_detail="Found by my YOLO model"))

cols = ["id", "name", "park", "type", "lit", "source", "source_detail", "confidence", "geometry"]
allp = pd.concat([osm.reindex(columns=cols)] + [e.reindex(columns=cols) for e in extra],
                 ignore_index=True)
allp = gpd.GeoDataFrame(allp, geometry="geometry", crs=UTM)

# municipality
allp = gpd.sjoin(allp, muni[["muni", "geometry"]], predicate="within", how="left")
allp = allp.drop(columns="index_right").drop_duplicates("id")

# washrooms
near = gpd.sjoin_nearest(allp[["geometry"]], toilets, distance_col="wc_m", how="left")
allp["washroom_m"] = near.groupby(level=0)["wc_m"].min().round(0)
allp["washroom"] = allp["washroom_m"] <= WASHROOM_M

# tidy fields
allp["lit"] = allp["lit"].fillna("").map(lambda v: "yes" if v == "yes" else "no" if v == "no" else "unknown")
allp["type"] = allp["type"].fillna("unknown").replace("", "unknown")
allp["name"] = allp["name"].fillna("")
allp["park"] = allp["park"].fillna("")
allp["muni"] = allp["muni"].fillna("")
if add_booking_and_cost:
    allp = add_booking_and_cost(allp)
else:
    for c in ("booking_url", "booking_how", "cost_basis", "prime_hours"):
        allp[c] = ""
    for c in ("cost_low", "cost_high", "cost_reg_low", "cost_reg_high"):
        allp[c] = None
allp = allp.to_crs(WGS)

features = []
for _, r in allp.iterrows():
    features.append({
        "type": "Feature",
        "geometry": {"type": "Point",
                     "coordinates": [round(r.geometry.x, 6), round(r.geometry.y, 6)]},
        "properties": {
            "id": r["id"], "name": r["name"], "park": r["park"], "muni": r["muni"],
            "type": r["type"], "lit": r["lit"], "washroom": bool(r["washroom"]),
            "washroom_m": None if pd.isna(r["washroom_m"]) else int(r["washroom_m"]),
            "source": r["source"], "source_detail": r["source_detail"],
            "confidence": None if pd.isna(r["confidence"]) else round(float(r["confidence"]), 2),
            "booking_url": r["booking_url"], "booking_how": r["booking_how"],
            "cost_low": r["cost_low"], "cost_high": r["cost_high"],
            "cost_reg_low": r["cost_reg_low"], "cost_reg_high": r["cost_reg_high"],
            "prime_hours": r["prime_hours"], "cost_basis": r["cost_basis"],
        },
    })
(DOCS_DATA / "diamonds.geojson").write_text(
    json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")))

summary = {
    "updated": date.today().isoformat(),
    "total": len(features),
    "by_source": allp["source"].value_counts().to_dict(),
    "by_muni": allp.groupby(["muni", "source"]).size().unstack(fill_value=0).to_dict("index"),
}
(DOCS_DATA / "summary.json").write_text(json.dumps(summary, indent=2))
print(json.dumps({k: summary[k] for k in ("updated", "total", "by_source")}, indent=2))