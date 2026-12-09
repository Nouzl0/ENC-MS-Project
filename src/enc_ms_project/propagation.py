"""Noise at arbitrary receivers from all nearby road segments.

Each segment is split into straight pieces; a piece contributes the energy
G = 25 phi / (pi d) times its 25 m emission level (see noise.piece_gain), and
the contributions of all pieces within the radius are summed. Optionally,
buildings shield: the straight path from the nearest point of a segment to the
receiver is intersected with the footprints. All buildings crossed are treated
as one thick barrier (from the first to the last crossed facade, at the height
of the tallest one) and attenuate by diffraction over the roof (Maekawa).

The result is a sparse matrix W (receivers x segments): receiver energy =
W @ 10^(L25/10), so hourly or per-period levels of any scenario reuse the same
geometry.
"""
from dataclasses import dataclass

import numpy as np
import shapely

from . import noise
from .config import VALIDATION_RADIUS_M


@dataclass
class Weights:
    rows: np.ndarray  # receiver index
    cols: np.ndarray  # segment index
    w: np.ndarray  # energy factor including shielding
    shield_db: np.ndarray  # barrier attenuation per pair (0 without buildings)
    n: int

    def levels(self, l25):
        """Receiver levels for segment levels at 25 m; l25 is (segments,) or (segments, T)."""
        e = noise.energy(np.asarray(l25))
        out = np.zeros((self.n,) + e.shape[1:])
        contrib = self.w.reshape((-1,) + (1,) * (e.ndim - 1)) * e[self.cols]
        np.add.at(out, self.rows, contrib)
        return noise.to_db(out)


def pieces(segs):
    ax, ay, bx, by, owner = [], [], [], [], []
    for i, s in enumerate(segs):
        if s.tunnel:
            continue
        for part in s.parts_xy():
            for k in range(len(part) - 1):
                if np.hypot(*(part[k + 1] - part[k])) > 0.3:
                    ax.append(part[k][0]), ay.append(part[k][1])
                    bx.append(part[k + 1][0]), by.append(part[k + 1][1])
                    owner.append(i)
    ax, ay, bx, by = map(np.array, (ax, ay, bx, by))
    lines = shapely.linestrings(np.stack([np.column_stack([ax, ay]), np.column_stack([bx, by])], axis=1))
    return {"ax": ax, "ay": ay, "bx": bx, "by": by, "seg": np.array(owner), "lines": lines,
            "tree": shapely.STRtree(lines)}


def segment_geoms(segs):
    out = []
    for s in segs:
        parts = [shapely.linestrings(p) for p in s.parts_xy() if len(p) >= 2]
        out.append(parts[0] if len(parts) == 1 else shapely.multilinestrings(parts))
    return np.array(out)


def weights(px, py, segs, pcs, bld=None, seg_geoms=None, radius=VALIDATION_RADIUS_M):
    px, py = np.asarray(px, float), np.asarray(py, float)
    pts = shapely.points(px, py)
    pi, ki = pcs["tree"].query(pts, predicate="dwithin", distance=radius)
    g = noise.piece_gain(px[pi], py[pi], pcs["ax"][ki], pcs["ay"][ki], pcs["bx"][ki], pcs["by"][ki])
    seg = pcs["seg"][ki]
    n_seg = len(segs)
    key = pi.astype(np.int64) * n_seg + seg
    uniq, inv = np.unique(key, return_inverse=True)
    w = np.bincount(inv, weights=g)
    rows, cols = (uniq // n_seg).astype(int), (uniq % n_seg).astype(int)
    shield = np.zeros(len(w))
    if bld is not None:
        if seg_geoms is None:
            seg_geoms = segment_geoms(segs)
        rays = shapely.shortest_line(seg_geoms[cols], pts[rows])  # from the road to the receiver
        coords = shapely.get_coordinates(rays).reshape(-1, 2, 2)
        src = shapely.points(coords[:, 0, 0], coords[:, 0, 1])
        rec = shapely.points(coords[:, 1, 0], coords[:, 1, 1])
        total = shapely.length(rays)
        rr, bb = bld.tree.query(rays, predicate="intersects")
        if len(rr):
            inter = shapely.intersection(rays[rr], bld.polys[bb])
            a_k = shapely.distance(src[rr], inter)
            b_k = shapely.distance(rec[rr], inter)
            a = np.full(len(w), np.inf)
            b = np.full(len(w), np.inf)
            h = np.zeros(len(w))
            np.minimum.at(a, rr, a_k)
            np.minimum.at(b, rr, b_k)
            np.maximum.at(h, rr, bld.heights[bb])
            hit = np.isfinite(a)
            thick = np.maximum(total[hit] - a[hit] - b[hit], 0.0)
            delta = noise.path_difference(a[hit], thick, b[hit], h[hit])
            shield[hit] = noise.barrier_attenuation(delta)
            w = w * 10 ** (-0.1 * shield)
    return Weights(rows, cols, w, shield, len(px))
