"""Municipal and national data: Toronto parks with diamonds, Toronto washrooms, ODRSF.

Saves to data/processed/:
  toronto_diamond_parks.geojson  Toronto parks whose amenity list mentions a diamond
  toronto_washrooms.geojson      Toronto park washrooms
  odrsf_diamonds.geojson         ODRSF rows that look like ball diamonds (only if the CSV is in data/raw/odrsf)
"""
import re

import geopandas as gpd
import pandas as pd

from common import PROCESSED, RAW, WGS

CKAN = "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset"
PARKS_URL = (f"{CKAN}/cbea3a67-9168-4c6d-8186-16ac1a795b5b/resource/"
             "f6cdcd50-da7b-4ede-8e60-c3cdba70b559/download/parks-and-recreation-facilities-4326.geojson")
WASH_URL = (f"{CKAN}/394b9f09-d5d6-43dc-a7a0-660c99fc2318/resource/"
            "8a9905cf-1b5b-49ca-8359-ac7971099b24/download/washroom-facilities-4326.geojson")
BALL = re.compile(r"diamond|baseball|softball", re.I)

muni = gpd.read_file(PROCESSED / "municipalities.geojson")

# ---------- Toronto parks with diamonds ----------
print("Downloading Toronto parks and recreation facilities...")
parks = gpd.read_file(PARKS_URL)
print("  Columns:", list(parks.columns))
amen_col = next(c for c in parks.columns if c.lower().startswith("amenit"))
tokens = (parks[amen_col].dropna().astype(str)
          .str.split(r"[,;|]").explode().str.strip())
print("  Amenity values that look like diamonds:",
      sorted(set(t for t in tokens if BALL.search(t))))
dp = parks[parks[amen_col].astype(str).str.contains(BALL, na=False)].copy()
dp["geometry"] = dp.geometry.representative_point()
name_col = next((c for c in dp.columns if c.lower() == "assetname"), None)
id_col = next((c for c in dp.columns if c.lower() == "assetid"), None)
out = gpd.GeoDataFrame({
    "city_id": dp[id_col].astype(str) if id_col else dp.index.astype(str),
    "name": dp[name_col] if name_col else "",
    "amenities": dp[amen_col].astype(str),
    "muni": "Toronto",
    "geometry": dp.geometry,
}, crs=WGS)
out.to_file(PROCESSED / "toronto_diamond_parks.geojson", driver="GeoJSON")
print(f"  {len(out)} Toronto parks list a diamond")

# ---------- Toronto washrooms ----------
print("Downloading Toronto washrooms...")
wash = gpd.read_file(WASH_URL)
wash["geometry"] = wash.geometry.representative_point()
wash[["geometry"]].assign(src="toronto").to_file(
    PROCESSED / "toronto_washrooms.geojson", driver="GeoJSON")
print(f"  {len(wash)} washrooms")

# ---------- ODRSF (manual download, see guide step 1.3) ----------
csvs = sorted((RAW / "odrsf").glob("*.csv"))
if not csvs:
    print("No ODRSF CSV in data/raw/odrsf, skipping (keeping any existing odrsf_diamonds.geojson)")
else:
    df = None
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            df = pd.read_csv(csvs[0], encoding=enc, low_memory=False)
            break
        except UnicodeDecodeError:
            continue
    df.columns = [c.strip().lower() for c in df.columns]
    print("  ODRSF columns:", list(df.columns))
    lat = next(c for c in df.columns if c.startswith("lat"))
    lon = next(c for c in df.columns if c.startswith("lon"))
    text_cols = [c for c in df.columns if "name" in c or "type" in c]
    mask = df[text_cols].astype(str).apply(lambda col: col.str.contains(BALL, na=False)).any(axis=1)
    df = df[mask]
    df[lat] = pd.to_numeric(df[lat], errors="coerce")
    df[lon] = pd.to_numeric(df[lon], errors="coerce")
    df = df.dropna(subset=[lat, lon])
    g = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df[lon], df[lat]), crs=WGS)
    g = gpd.sjoin(g, muni[["muni", "geometry"]], predicate="within").drop(columns="index_right")
    name = next((c for c in g.columns if "facility_name" in c or c == "name"), text_cols[0])
    g = g.rename(columns={name: "name"})[["name", "muni", "geometry"]]
    g.to_file(PROCESSED / "odrsf_diamonds.geojson", driver="GeoJSON")
    print(f"  {len(g)} ODRSF diamonds in the study area")
    print(g.groupby("muni").size().to_string())