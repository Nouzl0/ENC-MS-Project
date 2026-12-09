"""Road segments with yearly traffic (BKOM "Intenzita dopravy", data.brno.cz, ArcGIS).

`car_25` is the annual average daily traffic (AADT) of motor vehicles in 2025 in
thousands (both directions, rounded to whole thousands); `truc_25` is the share
of trucks and buses in %. The layer has no names or speed limits; those come
from OpenStreetMap (see streets.py).
"""
import json
from dataclasses import dataclass, field
from datetime import date

import numpy as np

from .. import geo
from ..config import DATA, HEAVY_SHARE_CAP_PCT, MIN_AADT, SENSOR_SEGMENT_RADIUS_M
from .http import get_json

URL = (
    "https://services6.arcgis.com/fUWVlHWZNxUvTUh8/arcgis/rest/services/"
    "intenzita_dopravy_pentlogram_2024/FeatureServer/0/query"
)
FIELDS = "objectid,no,car_24,truc_24,car_25,truc_25"
CACHE = DATA / "traffic.json"


@dataclass
class Segment:
    id: str
    objectid: int
    aadt: float  # vehicles per day, both directions (2025)
    heavy_pct: float  # trucks and buses, % of AADT (capped)
    heavy_flag: bool  # True if the published share was implausible and capped
    parts: list  # list of paths [[lon, lat], ...]
    near_sensor_only: bool = False  # below MIN_AADT, included only because a sensor observes it
    # --- set by streets.py (OpenStreetMap) ---
    name: str = ""
    highway: str = ""
    speed_kmh: float = 50.0
    speed_source: str = "default"
    surface: str = ""
    tunnel: bool = False  # in a tunnel: no noise at the surface
    # --- set by buildings.py ---
    receiver_m: float = 15.0
    fronting: bool = False  # True if a building faces the segment within RAY_MAX_M
    facade_side: str = ""
    # --- derived ---
    xy: np.ndarray = field(default=None, repr=False)
    length_m: float = 0.0

    def __post_init__(self):
        if self.xy is None:
            self.xy = geo.path_to_xy(self.path)
            self.length_m = sum(geo.geodesic_length_m(p) for p in self.parts)

    @property
    def path(self):
        """All vertices of all parts in order (parts are almost always one)."""
        return [p for part in self.parts for p in part]

    @property
    def centroid(self):
        a = np.asarray(self.path)
        return float(a[:, 0].mean()), float(a[:, 1].mean())

    def parts_xy(self):
        return [geo.path_to_xy(p) for p in self.parts]


def _query(where, extra=None):
    """All features matching `where`, paging past the 2,000-record limit."""
    out, offset = [], 0
    while True:
        params = {
            "where": where, "outFields": FIELDS, "orderByFields": "objectid",
            "resultOffset": offset, "resultRecordCount": 2000, "outSR": 4326, "f": "json",
            **(extra or {}),
        }
        page = get_json(URL, params)["features"]
        out += page
        if len(page) < 2000:
            return out
        offset += len(page)


def fetch(sensor_points=()):
    """Download segments with AADT >= MIN_AADT plus segments near vehicle sensors."""
    main = _query(f"car_25>={MIN_AADT // 1000}")
    near = []
    for lon, lat in sensor_points:
        near += _query("car_25 IS NOT NULL", {
            "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
            "distance": SENSOR_SEGMENT_RADIUS_M, "units": "esriSRUnit_Meter"})
    data = {"fetched": date.today().isoformat(), "main": main, "near_sensors": near}
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(data), encoding="utf-8")
    return data


def load():
    """Segments from the cache (run `enc-ms-project fetch` first)."""
    data = json.loads(CACHE.read_text(encoding="utf-8"))
    seen, segs = set(), []
    for group in ("main", "near_sensors"):
        for f in data[group]:
            a = f["attributes"]
            if a["objectid"] in seen or not f.get("geometry"):
                continue
            seen.add(a["objectid"])
            share = float(a["truc_25"] if a["truc_25"] is not None else (a["truc_24"] or 0))
            segs.append(Segment(
                id=f"seg{a['objectid']}",
                objectid=a["objectid"],
                aadt=float(a["car_25"]) * 1000,
                heavy_pct=min(share, HEAVY_SHARE_CAP_PCT),
                heavy_flag=share > HEAVY_SHARE_CAP_PCT,
                parts=f["geometry"]["paths"],
                near_sensor_only=group == "near_sensors" and a["car_25"] * 1000 < MIN_AADT,
            ))
    return [s for s in segs if s.aadt > 0 and s.length_m > 1]


def fetched_date():
    return json.loads(CACHE.read_text(encoding="utf-8"))["fetched"]
