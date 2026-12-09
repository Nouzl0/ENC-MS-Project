"""Comparison of the modelled long-term level Lden with the official 2022 noise map.

Receivers are placed perpendicular to the midpoint of every segment, on both
sides, at VALIDATION_DISTANCES_M from the road axis (points inside buildings
are skipped). The modelled Lden at each receiver sums all segments within the
radius (finite line pieces), once in free field and once with building
shielding. The official map gives a 5 dB band; we report the share of
receivers whose estimate falls in the official band, the mean difference to
the band midpoint (bias) and the mean absolute difference.

Notes for interpretation: the official map is computed with CNOSSOS-EU and the
full road network (also streets below 3,000 vehicles per day, which this model
leaves out), real terrain, noise barriers and reflections; it is the reference,
not the truth.
"""
from dataclasses import dataclass

import numpy as np

from . import geo, noise, propagation
from .config import VALIDATION_DISTANCES_M


@dataclass
class Validation:
    px: np.ndarray
    py: np.ndarray
    seg: np.ndarray
    dist: np.ndarray
    band: np.ndarray  # official band index (-1 = below 50 dB)
    lden_free: np.ndarray
    lden_shielded: np.ndarray
    shield_db: np.ndarray  # attenuation of the receiver's own segment by buildings
    metrics: dict


def receivers(segs, bld, distances=VALIDATION_DISTANCES_M):
    px, py, owner, dist = [], [], [], []
    for i, s in enumerate(segs):
        if s.tunnel or s.near_sensor_only:
            continue
        p, t = geo.point_at_fraction(s.xy, 0.5)
        n = np.array([-t[1], t[0]])
        for sgn in (1, -1):
            for d in distances:
                q = p + sgn * d * n
                px.append(q[0]), py.append(q[1]), owner.append(i), dist.append(d)
    px, py = np.array(px), np.array(py)
    keep = ~bld.inside(px, py)
    return px[keep], py[keep], np.array(owner)[keep], np.array(dist)[keep]


def _metrics(est, band, mid, bands):
    ok = band >= 0
    lo = np.array([bands[b][0] if b >= 0 else -np.inf for b in band])
    hi = np.array([bands[b][1] + 1 if b >= 0 else 50 for b in band])
    within = (est >= lo) & (est < hi)
    diff = est[ok] - mid[ok]
    return {
        "n": int(len(est)), "n_mapped": int(ok.sum()),
        "within_band": float(within.mean()),
        "within_band_mapped": float(within[ok].mean()),
        "within_one_band": float((np.abs(diff) <= 7.5).mean()),
        "bias_db": float(diff.mean()), "mae_db": float(np.abs(diff).mean()),
        "rmse_db": float(np.sqrt((diff ** 2).mean())),
        "corr": float(np.corrcoef(est[ok], mid[ok])[0, 1]),
    }


def run(segs, bld, nm, l25, log=print):
    """l25: (S, 24) emission at 25 m of the scenario to compare (normally the baseline)."""
    px, py, owner, dist = receivers(segs, bld)
    band, mapped = nm.lookup(px, py)
    n_unmapped = int((~mapped).sum())
    px, py, owner, dist, band = px[mapped], py[mapped], owner[mapped], dist[mapped], band[mapped]
    pcs = propagation.pieces(segs)
    geoms = propagation.segment_geoms(segs)
    w_free = propagation.weights(px, py, segs, pcs)
    w_sh = propagation.weights(px, py, segs, pcs, bld, geoms)
    lden_free = noise.period_levels(w_free.levels(l25))["Lden"]
    lden_sh = noise.period_levels(w_sh.levels(l25))["Lden"]
    own = w_sh.rows * len(segs) + w_sh.cols
    key = np.arange(len(px)) * len(segs) + owner
    pos = np.searchsorted(own, key)
    pos = np.clip(pos, 0, len(own) - 1)
    shield_own = np.where(own[pos] == key, w_sh.shield_db[pos], 0.0)

    mid = np.array([nm.band_mid(b) for b in band])
    metrics = {"free": _metrics(lden_free, band, mid, nm.bands),
               "shielded": _metrics(lden_sh, band, mid, nm.bands)}
    for d in sorted(set(dist)):
        sel = dist == d
        metrics[f"shielded_{d:.0f}m"] = _metrics(lden_sh[sel], band[sel], mid[sel], nm.bands)
        metrics[f"free_{d:.0f}m"] = _metrics(lden_free[sel], band[sel], mid[sel], nm.bands)
    metrics["n_unmapped"] = n_unmapped
    m0, m1 = metrics["free"], metrics["shielded"]
    log(f"Validation vs. noise map 2022 ({m1['n']} receivers in the mapped area, {m1['n_mapped']} in a band, "
        f"{n_unmapped} outside the map left out): "
        f"in band {m0['within_band_mapped']:.0%} -> {m1['within_band_mapped']:.0%} with buildings, "
        f"bias {m0['bias_db']:+.1f} -> {m1['bias_db']:+.1f} dB, MAE {m0['mae_db']:.1f} -> {m1['mae_db']:.1f} dB.")
    return Validation(px, py, owner, dist, band, lden_free, lden_sh, shield_own, metrics)
