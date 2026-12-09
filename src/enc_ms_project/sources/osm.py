"""OpenStreetMap roads and buildings via the Overpass API (data (c) OpenStreetMap contributors, ODbL).

Roads give street names, speed limits and surfaces; buildings give the first row
of houses along each street and the shielding behind it. Both are downloaded
once in tiles and cached in a compact form.
"""
import json
import time

import numpy as np

from ..config import DATA
from .http import post_form_json

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]
ROADS = DATA / "osm_roads.json"
BUILDINGS = DATA / "osm_buildings.json"
HIGHWAYS = "motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service"
ROAD_TAGS = ("name", "ref", "highway", "maxspeed", "maxspeed:forward", "maxspeed:backward",
             "surface", "lanes", "tunnel", "bridge")


def _overpass(query):
    last = None
    for _ in range(2):
        for ep in ENDPOINTS:
            try:
                return post_form_json(ep, {"data": query}, timeout=400)["elements"]
            except Exception as e:  # try the next mirror
                last = e
        time.sleep(30)
    raise RuntimeError(f"Overpass failed: {last}")


def _tiles(bbox, n_lat, n_lon):
    s, w, n, e = bbox
    lats = np.linspace(s, n, n_lat + 1)
    lons = np.linspace(w, e, n_lon + 1)
    for i in range(n_lat):
        for j in range(n_lon):
            yield lats[i], lons[j], lats[i + 1], lons[j + 1]


def _geom(el):
    return [[round(p["lon"], 6), round(p["lat"], 6)] for p in el.get("geometry", []) if p]


def fetch_roads(bbox):
    s, w, n, e = bbox
    q = (f'[out:json][timeout:300];way["highway"~"^({HIGHWAYS})(_link)?$"]'
         f"({s},{w},{n},{e});out tags geom;")
    roads = []
    for el in _overpass(q):
        tags = el.get("tags", {})
        if el["type"] == "way" and el.get("geometry"):
            roads.append({"id": el["id"], "tags": {k: tags[k] for k in ROAD_TAGS if k in tags},
                          "path": _geom(el)})
    DATA.mkdir(exist_ok=True)
    ROADS.write_text(json.dumps(roads), encoding="utf-8")


def _height(tags):
    """Building height in metres from `height` or `building:levels`, else None."""
    for key in ("height", "building:height"):
        v = tags.get(key, "").replace(",", ".").replace("m", "").strip()
        try:
            h = float(v)
            if 2 <= h <= 250:
                return round(h, 1)
        except ValueError:
            pass
    lv = tags.get("building:levels", "").replace(",", ".")
    try:
        levels = float(lv)
        if 0 < levels <= 60:
            roof = float(tags.get("roof:levels", "0").replace(",", ".") or 0)
            return round(3.0 * (levels + 0.5 * roof), 1)
    except ValueError:
        pass
    return None


def fetch_buildings(bbox, n_lat=5, n_lon=5):
    """Building footprints (ways and multipolygon relations) in tiles; deduplicated by OSM id."""
    out = {}
    for s, w, n, e in _tiles(bbox, n_lat, n_lon):
        q = (f'[out:json][timeout:300];(way["building"]({s},{w},{n},{e});'
             f'relation["building"]["type"="multipolygon"]({s},{w},{n},{e}););out tags geom;')
        for el in _overpass(q):
            tags = el.get("tags", {})
            if tags.get("building") in ("roof", "no", "construction", "ruins", "carport"):
                continue
            key = f"{el['type'][0]}{el['id']}"
            if key in out:
                continue
            if el["type"] == "way":
                rings = {"outer": [_geom(el)], "inner": []}
            else:
                rings = {"outer": [], "inner": []}
                for m in el.get("members", []):
                    if m.get("type") == "way" and m.get("geometry") and m.get("role") in rings:
                        rings[m["role"]].append(_geom(m))
            out[key] = {"id": key, "h": _height(tags), "outer": rings["outer"], "inner": rings["inner"],
                        "levels": tags.get("building:levels"), "type": tags.get("building")}
        time.sleep(2)  # be polite to the public Overpass servers
    BUILDINGS.write_text(json.dumps(list(out.values())), encoding="utf-8")


def load_roads():
    return json.loads(ROADS.read_text(encoding="utf-8"))


def load_buildings():
    return json.loads(BUILDINGS.read_text(encoding="utf-8"))
