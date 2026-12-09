"""Official strategic noise map of Brno 2022 ("Úroveň hluku 2022", data.brno.cz).

Eight multipolygons, one per 5 dB band of Lden (50-54 ... 85-89 dB). A point
outside all bands is below 50 dB (or outside the mapped area). Esri polygons
may contain holes and islands; a point lies in a band if it is inside an odd
number of that band's rings (even-odd rule), which handles any nesting.
"""
import json

import numpy as np
import shapely

from .. import geo
from ..config import DATA
from .http import get_json

URL = "https://gis.brno.cz/ags1/rest/services/ODAE/ODAE_uroven_hluku_2022/FeatureServer/0/query"
CACHE = DATA / "noisemap_2022.json"


def fetch():
    data = get_json(URL, {
        "where": "1=1", "outFields": "lden,db_low,db_high", "outSR": 4326,
        "geometryPrecision": 6, "maxAllowableOffset": 0.00003, "f": "json",
    }, timeout=600)
    DATA.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(data["features"]), encoding="utf-8")


class NoiseMap:
    def __init__(self):
        feats = json.loads(CACHE.read_text(encoding="utf-8"))
        rings, band_of_ring = [], []
        self.bands = []
        for i, f in enumerate(sorted(feats, key=lambda f: f["attributes"]["db_low"])):
            a = f["attributes"]
            self.bands.append((a["db_low"], a["db_high"]))
            for ring in f["geometry"]["rings"]:
                if len(ring) >= 4:
                    xy = geo.path_to_xy(ring)
                    rings.append(shapely.polygons(xy))
                    band_of_ring.append(i)
        self.rings = np.array(rings)
        self.band_of_ring = np.array(band_of_ring)
        self.tree = shapely.STRtree(self.rings)

    def band_index(self, x, y):
        """Index into self.bands for each point (local metres), -1 if below 50 dB."""
        pts = shapely.points(np.asarray(x), np.asarray(y))
        pi, ri = self.tree.query(pts, predicate="within")
        n_bands = len(self.bands)
        counts = np.zeros((len(pts), n_bands), dtype=int)
        np.add.at(counts, (pi, self.band_of_ring[ri]), 1)
        inside = counts % 2 == 1
        out = np.full(len(pts), -1)
        has = inside.any(axis=1)
        # bands do not overlap; if rounding makes a point hit two, take the louder
        out[has] = n_bands - 1 - np.argmax(inside[has][:, ::-1], axis=1)
        return out

    def lookup(self, x, y, snap_m=0.0, mapped_m=100.0):
        """(band index, mapped flag) per point.

        A point with no band polygon within `mapped_m` is outside the mapped area
        (the map covers the Brno agglomeration only, and every road with traffic
        produces at least 50 dB nearby). With `snap_m`, a point that falls into a
        hole of the map (where a building is) takes the nearest band within that
        distance.
        """
        x, y = np.asarray(x, float), np.asarray(y, float)
        idx = self.band_index(x, y)
        pts = shapely.points(x, y)
        pi, _ = self.tree.query(pts, predicate="dwithin", distance=mapped_m)
        mapped = np.zeros(len(pts), bool)
        mapped[pi] = True
        if snap_m > 0:
            sel = np.where((idx < 0) & mapped)[0]
            if len(sel):
                qi, ri = self.tree.query_nearest(pts[sel], max_distance=snap_m)
                idx[sel[qi]] = self.band_of_ring[ri]
        return idx, mapped

    def band_label(self, idx, mapped=True):
        if not mapped:
            return "not mapped"
        if idx < 0:
            return "<50"
        lo, hi = self.bands[idx]
        return f"{lo}-{hi}"

    def band_mid(self, idx):
        """Band midpoint in dB (e.g. 65-69 -> 67.5); below-50 points get 47.5."""
        if idx < 0:
            return 47.5
        lo, hi = self.bands[idx]
        return (lo + hi + 1) / 2
