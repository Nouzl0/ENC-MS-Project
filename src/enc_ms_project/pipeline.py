"""The whole model, from cached data to results (no output files; see cli.py)."""
from dataclasses import dataclass, field

import numpy as np

from . import buildings, geo, noise, propagation, simulate, streets, traffic, validate
from .config import LIMITS, MC_RUNS, PRIMARY_LIMIT, QUIET_SIDE_LDEN, SEED
from .sources import noisemap, sensors
from .sources import traffic as traffic_src

REAR_OFFSET_M = 2.0


@dataclass
class BuildingResults:
    index: np.ndarray  # building index into Buildings
    seg: np.ndarray  # dominant segment
    facade_m: np.ndarray
    front: dict  # scenario key -> {period: (B,)}
    rear: dict  # period -> (B,) baseline, NaN if the rear point is inside another building
    rear_shield_db: np.ndarray  # attenuation of the dominant segment at the rear facade
    over: dict  # scenario key -> (B,) bool


@dataclass
class State:
    segs: list
    tm: traffic.TrafficModel
    sensor_match: dict
    bld: buildings.Buildings
    front_row: buildings.FrontRow
    inp: simulate.Inputs
    results: dict
    val: validate.Validation
    seg_band: list
    bres: BuildingResults
    data_date: str
    limit: str = PRIMARY_LIMIT
    runs: int = MC_RUNS
    streets: dict = field(default_factory=dict)  # name -> [segment indices]


def building_levels(segs, bld, fr, results, pcs, geoms, limit=PRIMARY_LIMIT):
    """Front and rear facade levels of every first-row building.

    Each building takes the segment that is loudest at its facade. The front level is that
    segment's level moved to the facade distance; the rear point lies REAR_OFFSET_M behind the
    building and gets the level from all nearby segments, shielded by buildings.
    """
    lim = LIMITS[limit]
    idx = np.array(sorted(fr.by_building))
    base25 = noise.period_levels(results["baseline"].l25)
    seg, fac, rear = [], [], []
    for b in idx:
        cands = fr.by_building[b]
        i, d, depth, o, u = max(cands, key=lambda c: base25["Lden"][c[0]] + noise.distance_correction(c[1]))
        seg.append(i), fac.append(d)
        rear.append(o + u * (d + depth + REAR_OFFSET_M))
    seg, fac, rear = np.array(seg), np.array(fac), np.array(rear)
    dc = noise.distance_correction(fac)
    front, over = {}, {}
    for k, r in results.items():
        p25 = noise.period_levels(r.l25)
        front[k] = {name: v[seg] + dc for name, v in p25.items()}
        over[k] = (front[k]["L16"] > lim["day"]) | (front[k]["L8"] > lim["night"])
    w = propagation.weights(rear[:, 0], rear[:, 1], segs, pcs, bld, geoms)
    rear_lv = noise.period_levels(w.levels(results["baseline"].l25))
    inside = bld.inside(rear[:, 0], rear[:, 1])
    for k in rear_lv:
        rear_lv[k] = np.where(inside, np.nan, rear_lv[k])
    key = np.arange(len(idx)) * len(segs) + seg
    own = w.rows * len(segs) + w.cols
    pos = np.clip(np.searchsorted(own, key), 0, max(len(own) - 1, 0))
    shield = np.where(own[pos] == key, w.shield_db[pos], 0.0)
    return BuildingResults(idx, seg, fac, front, rear_lv, shield, over)


def quiet_side(br):
    return br.rear["Lden"] < QUIET_SIDE_LDEN


def run(runs=MC_RUNS, seed=SEED, log=print):
    series = sensors.load()
    tm = traffic.build(series)
    log(f"Traffic profile from {sum(p.usable for p in tm.series)} sensor series with enough daylight data "
        f"(of {len(tm.series)} vehicle series).")
    segs = traffic_src.load()
    streets.enrich(segs, log)
    bld = buildings.load()
    log(f"Buildings: {len(bld)} footprints, {int(bld.height_known.sum())} with a known height.")
    fr = buildings.first_row(segs, bld, log)
    inp = simulate.Inputs.from_segments(segs)
    results = simulate.run_all(inp, tm, runs=runs, seed=seed, log=log)
    nm = noisemap.NoiseMap()
    val = validate.run(segs, bld, nm, results["baseline"].l25, log)

    # official band in front of each segment's receiver facade (midpoint, 2 m towards the road,
    # because the official map leaves holes where the buildings are)
    bx, by = [], []
    for s in segs:
        p, t = geo.point_at_fraction(s.xy, 0.5)
        n = np.array([-t[1], t[0]]) * (1 if s.facade_side != "right" else -1)
        q = p + n * max(s.receiver_m - 2.0, 4.0)
        bx.append(q[0]), by.append(q[1])
    idx, mapped = nm.lookup(np.array(bx), np.array(by), snap_m=10.0)
    seg_band = [nm.band_label(b, m) for b, m in zip(idx, mapped)]

    pcs = propagation.pieces(segs)
    geoms = propagation.segment_geoms(segs)
    bres = building_levels(segs, bld, fr, results, pcs, geoms)
    log(f"First-row buildings over the limit: {int(bres.over['baseline'].sum())} of {len(bres.index)}; "
        f"with a quiet side: {int(np.nansum(quiet_side(bres)))}.")

    match = traffic.match_sensors(tm, segs, max_m=300.0)
    by_street = {}
    for i, s in enumerate(segs):
        if s.name:
            by_street.setdefault(s.name, []).append(i)
    return State(segs, tm, match, bld, fr, inp, results, val, seg_band, bres,
                 traffic_src.fetched_date(), PRIMARY_LIMIT, runs, by_street)
