"""Hourly traffic sensors of Brno ("Dopravní senzory Brno", data.brno.cz).

Two ZIP packages: the running year and closed years. Only TSB locations count
motor vehicles; the BKOM counters in the package count pedestrians and cyclists.
Times are local (Europe/Prague). A missing row means a missing measurement,
except inside an hour where a site reports vehicle classes separately: there an
absent class is taken as zero vehicles of that class.
"""
import csv
import io
import json
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from ..config import DATA
from .http import get_bytes

ITEMS = {
    "live": "06c50cdcd35644f49496168df4badd7b",
    "history": "b3bd49f307864497962634c6d936006a",
}
ZIP_URL = "https://www.arcgis.com/sharing/rest/content/items/{}/data"

# Categories ("rada") that are motor vehicles; heavy = trucks and buses (RLS-90 "Lkw" > 2.8 t).
VEHICLE = {"auta", "dodávky", "nákladní vozidla", "autobusy", "osobní vozidla", "celkem"}
HEAVY = {"nákladní vozidla", "autobusy"}
# Locations not representative of road traffic: náměstí Svobody is a pedestrian zone
# (only permitted vehicles), Riviéra counts cars entering a recreation area.
EXCLUDE = {"namesti_svobody", "riviera"}


@dataclass
class SensorSeries:
    """One hourly vehicle series (a location may report several sensor groups)."""
    key: str  # "<location>/<sensor group>"
    location: str
    name: str
    sensors: list
    lon: float | None
    lat: float | None
    classes: set = field(default_factory=set)
    # (date, hour) -> [total vehicles, heavy vehicles]
    hours: dict = field(default_factory=dict)

    @property
    def has_heavy(self):
        return bool(self.classes & HEAVY)


def _zip_path(kind):
    return DATA / f"sensors_{kind}.zip"


def fetch():
    DATA.mkdir(exist_ok=True)
    for kind, item in ITEMS.items():
        _zip_path(kind).write_bytes(get_bytes(ZIP_URL.format(item), timeout=300))


def _read_csv(z, name):
    with z.open(name) as f:
        return list(csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")))


def _sensor_ids(text):
    text = text.strip()
    if text.startswith("["):
        return [str(x) for x in json.loads(text)]
    return [text]


def load():
    """Vehicle series from both packages, merged by location and sensor group."""
    names, coords = {}, {}
    series = {}
    for kind in ITEMS:
        with zipfile.ZipFile(_zip_path(kind)) as z:
            for r in _read_csv(z, "lokality.csv"):
                names[(r["zdroj"], r["lokalita"])] = r["nazev"]
            for r in _read_csv(z, "senzory.csv"):
                if r["latitude"] and r["longitude"]:
                    coords[(r["lokalita"], r["sensor"])] = (float(r["longitude"]), float(r["latitude"]))
            for info in z.infolist():
                n = info.filename
                if not (n.startswith("data/tsb/") and n.endswith("_pocty.csv")):
                    continue
                buckets = defaultdict(lambda: [0, 0])
                rows = _read_csv(z, n)
                for r in rows:
                    if r["rada"] not in VEHICLE or r["lokalita"] in EXCLUDE or r["pocet"] == "":
                        continue
                    key = f"{r['lokalita']}/{r['sensor']}"
                    if key not in series:
                        series[key] = SensorSeries(key, r["lokalita"], "", _sensor_ids(r["sensor"]), None, None)
                    s = series[key]
                    s.classes.add(r["rada"])
                    t = datetime.strptime(r["cas"], "%Y-%m-%d %H:%M")
                    b = buckets[(key, t.date(), t.hour)]
                    n_veh = float(r["pocet"])
                    b[0] += n_veh
                    if r["rada"] in HEAVY:
                        b[1] += n_veh
                for (key, d, h), b in buckets.items():
                    series[key].hours[(d, h)] = b  # live package wins over history on overlap
    for s in series.values():
        s.name = names.get(("tsb", s.location), s.location)
        pts = [coords[(s.location, sid)] for sid in s.sensors if (s.location, sid) in coords]
        if not pts:  # fall back to any sensor of the same location
            pts = [c for (loc, _), c in coords.items() if loc == s.location]
        if pts:
            s.lon = sum(p[0] for p in pts) / len(pts)
            s.lat = sum(p[1] for p in pts) / len(pts)
    return sorted(series.values(), key=lambda s: s.key)


def vehicle_locations(series):
    """(lon, lat) of every located vehicle series (used to fetch nearby segments)."""
    return sorted({(round(s.lon, 6), round(s.lat, 6)) for s in series if s.lon is not None})
