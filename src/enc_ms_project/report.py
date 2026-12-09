"""The twin view: a self-contained interactive HTML page (out/report.html).

A Leaflet map of the modelled streets coloured by noise, a run timeline, and
what-if controls (speed caps, heavy vehicles, surface, volume) that recompute
the noise live in the browser. The JavaScript mirrors the Python model
(noise.emission_lm25, simulate.Scenario); Python is the source of truth, and
the page checks itself against Python's baseline on load (see console).
"""
import json
from importlib import resources

import numpy as np
import shapely

from . import geo
from .config import DAY, EVENING, LEGAL_DAY, LIMITS, NIGHT, OUT, QUIET_SIDE_LDEN
from .twin import scenario_summary


def _r(a, nd=1):
    return np.round(np.asarray(a, float), nd).tolist()


def _latlon_path(path):
    return [[round(lat, 5), round(lon, 5)] for lon, lat in path]


def build_data(st):
    segs, base = st.segs, st.results["baseline"]
    mc = base.mc
    S = {
        "id": [s.id for s in segs], "name": [s.name for s in segs],
        "path": [_latlon_path(s.path) for s in segs],
        "aadt": [s.aadt for s in segs], "heavy": [s.heavy_pct for s in segs],
        "speed": [s.speed_kmh for s in segs], "surf": st.inp.surface_class.tolist(),
        "surfName": [s.surface or "asphalt?" for s in segs],
        "rec": _r(st.inp.receiver, 2), "assessed": st.inp.assessed.astype(int).tolist(),
        "tunnel": st.inp.tunnel.astype(int).tolist(),
        "band": st.seg_band,
        "pAny": _r(mc["p_any"], 2) if mc else None,
        "pDay": _r(mc["p_day"], 2) if mc else None, "pNight": _r(mc["p_night"], 2) if mc else None,
        "p05": [_r(x) for x in mc["hourly_p05"]] if mc else None,
        "p95": [_r(x) for x in mc["hourly_p95"]] if mc else None,
    }
    br = st.bres
    polys = []
    for b in br.index:
        g = shapely.simplify(st.bld.polys[b], 0.7)
        ext = g.exterior if g.geom_type == "Polygon" else max(g.geoms, key=lambda p: p.area).exterior
        xy = np.asarray(ext.coords)
        lon, lat = geo.to_lonlat(xy[:, 0], xy[:, 1])
        polys.append([[round(float(a), 5), round(float(o), 5)] for a, o in zip(lat, lon)])
    B = {"poly": polys, "seg": br.seg.tolist(), "d": _r(br.facade_m, 2), "h": _r(st.bld.heights[br.index]),
         "rearLden": [None if np.isnan(x) else round(float(x), 1) for x in br.rear["Lden"]],
         "id": [st.bld.ids[b] for b in br.index]}
    sensors = [{"name": p.name, "lat": p.lat, "lon": p.lon, "usable": p.usable, "days": int(sum(p.n_days.values())),
                "mean": round(p.annual_total) if p.usable else None}
               for p in st.tm.series if p.lon is not None]
    keep = ("key", "name", "over_any", "mc_mean", "mc_p05", "mc_p95", "buildings_over", "d_lden")
    rows = []
    for row in scenario_summary(st):
        sc = row["scenario"]
        rows.append({k: row[k] for k in keep} | {"speedCap": sc.speed_cap, "nightCap": sc.night_speed_cap,
                                                 "heavy": sc.heavy_factor, "surface": sc.surface_db,
                                                 "volume": sc.volume_factor})
    rng = np.random.default_rng(0)
    check = sorted(rng.choice(len(segs), size=min(25, len(segs)), replace=False).tolist())
    return {
        "segments": S, "buildings": B, "sensors": sensors, "scenarios": rows,
        "profile": _r(st.tm.profile, 6), "heavyRatio": _r(st.tm.heavy_ratio, 6),
        "dayProfiles": {day: _r(profile, 6) for day, profile in st.tm.profiles.items()},
        "dayFactors": st.tm.day_factor,
        "periods": {"day": DAY, "evening": EVENING, "night": NIGHT, "legalDay": LEGAL_DAY},
        "limits": LIMITS, "limit": st.limit, "quiet": QUIET_SIDE_LDEN,
        "dataDate": st.data_date, "runs": st.runs,
        "check": {"idx": check, "L16": _r(base.periods["L16"][check], 3),
                  "L8": _r(base.periods["L8"][check], 3), "Lden": _r(base.periods["Lden"][check], 3)},
    }


def page(data):
    """The twin view page: twin_view/page.html with its stylesheet, script and data inlined."""
    parts = resources.files(__package__) / "twin_view"
    html = (parts / "page.html").read_text(encoding="utf-8")
    css = (parts / "style.css").read_text(encoding="utf-8")
    js = (parts / "app.js").read_text(encoding="utf-8")
    # "</" inside the JSON would end the <script> element early
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return html.replace("__CSS__", css).replace("__JS__", js).replace("__DATA__", payload)


def write(st, path=None):
    """Write the twin view for a pipeline State to out/report.html (or `path`)."""
    path = path or OUT / "report.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page(build_data(st)), encoding="utf-8")
    return path
