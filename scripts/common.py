"""Shared settings and helpers for every script in this project."""
from pathlib import Path
import json
import time

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
INTERIM = ROOT / "data" / "interim"
PROCESSED = ROOT / "data" / "processed"
DOCS_DATA = ROOT / "docs" / "data"
CHIPS = ROOT / "chips"
for p in (RAW, INTERIM, PROCESSED, DOCS_DATA, CHIPS):
    p.mkdir(parents=True, exist_ok=True)

UTM = "EPSG:26917"  # NAD83 / UTM zone 17N, metres. Covers all 15 municipalities.
WGS = "EPSG:4326"

HEADERS = {"User-Agent": "gta-diamonds/1.0 (https://github.com/godfreyma/gta-diamonds)"}

# ---------- Overpass ----------
# Public servers, tried in order. If one is busy, the next one gets the query.
OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]


def overpass(query, rounds=3):
    """POST a query to Overpass and return the JSON. Tries each server, then waits and repeats."""
    for i in range(rounds):
        for url in OVERPASS_URLS:
            try:
                r = requests.post(url, data={"data": query}, headers=HEADERS, timeout=400)
                if r.status_code == 200:
                    try:
                        return r.json()
                    except ValueError:  # 200 but not JSON: usually a busy or error page
                        print(f"{url} sent back non-JSON ({r.headers.get('Content-Type')}): "
                              f"{r.text[:200].strip()!r}")
                        continue
                print(f"{url} returned {r.status_code}: {r.text[:150].strip()}")
            except requests.RequestException as e:
                print(f"{url} error: {e}")
        wait = 60 * (i + 1)
        print(f"All servers busy. Waiting {wait}s (round {i + 1} of {rounds})")
        time.sleep(wait)
    raise RuntimeError("Overpass failed on every server. Try again in 30 minutes.")

# ---------- Imagery (SCOOP 2023, Open Government Licence - Ontario) ----------
IMAGE_SERVER = ("https://ws.geoservices.lrc.gov.on.ca/arcgis5/rest/services/"
                "AerialImagery/GEO_Imagery_Data_Service_2023to2027/ImageServer")
RASTER_FUNCTION = "SCOOP_2023"
BAND_IDS = None   # set to "0,1,2" if chips come out pink or red (Phase 0 test tells you)
CHIP_M = 192      # chip side in metres
CHIP_PX = 640     # chip side in pixels, so 0.3 m per pixel
RES = CHIP_M / CHIP_PX


def get_chip(xmin, ymin, path, size_m=CHIP_M, px=CHIP_PX):
    """Download one square chip (UTM 17N coords of its lower-left corner). Skips if cached."""
    path = Path(path)
    if path.exists() and path.stat().st_size > 2000:
        return True
    params = {
        "bbox": f"{xmin:.2f},{ymin:.2f},{xmin + size_m:.2f},{ymin + size_m:.2f}",
        "bboxSR": 26917,
        "imageSR": 26917,
        "size": f"{px},{px}",
        "format": "jpg",
        "f": "image",
        "renderingRule": json.dumps({"rasterFunction": RASTER_FUNCTION}),
    }
    if BAND_IDS:
        params["bandIds"] = BAND_IDS
    for i in range(3):
        try:
            r = requests.get(IMAGE_SERVER + "/exportImage", params=params,
                             headers=HEADERS, timeout=60)
            if r.ok and r.headers.get("Content-Type", "").startswith("image"):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(r.content)
                return True
            print(f"Bad response {r.status_code}: {r.text[:200]}")
        except requests.RequestException as e:
            print(f"Chip error: {e}")
        time.sleep(5 * (i + 1))
    return False


def is_blank(path):
    """True if a chip is empty (outside imagery coverage): almost no variation in pixels."""
    from PIL import Image, ImageStat
    with Image.open(path) as im:
        stat = ImageStat.Stat(im.convert("L"))
    return stat.stddev[0] < 6


def slug(text):
    return "".join(c.lower() if c.isalnum() else "_" for c in text).strip("_")