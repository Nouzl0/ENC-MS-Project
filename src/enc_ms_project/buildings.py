"""Buildings: the first row of houses along each street, and shielding behind them.

For every segment, perpendicular rays are cast on both sides every RAY_STEP_M
metres. The first building a ray hits within RAY_MAX_M of the road axis is a
first-row building; the hit distance is its facade distance and the length of
the ray inside it its depth. The segment's receiver is the median facade
distance of the nearer side (the side whose houses are more exposed). Segments
without any building within RAY_MAX_M fall back to RECEIVER_FALLBACK_M and are
flagged: there is no protected facade, so a limit cannot be exceeded there.
"""
from dataclasses import dataclass, field

import numpy as np
import shapely

from . import geo
from .config import (DEFAULT_BUILDING_HEIGHT_M, MIN_FACADE_M, RAY_MAX_M, RAY_START_M, RAY_STEP_M,
                     RECEIVER_FALLBACK_M)
from .sources import osm


@dataclass
class Buildings:
    ids: list
    polys: np.ndarray  # shapely geometries, local metres
    heights: np.ndarray
    height_known: np.ndarray
    kinds: list
    tree: shapely.STRtree = field(repr=False, default=None)

    def __post_init__(self):
        self.tree = shapely.STRtree(self.polys)

    def __len__(self):
        return len(self.ids)

    def __getstate__(self):  # the STRtree is rebuilt after unpickling
        return {k: v for k, v in self.__dict__.items() if k != "tree"}

    def __setstate__(self, state):
        self.__dict__.update(state)
        self.tree = shapely.STRtree(self.polys)

    def inside(self, x, y):
        """True for points inside any building."""
        pts = shapely.points(np.asarray(x), np.asarray(y))
        pi, _ = self.tree.query(pts, predicate="within")
        out = np.zeros(len(pts), bool)
        out[pi] = True
        return out


def _polygon(rec):
    outer = [shapely.linestrings(geo.path_to_xy(r)) for r in rec["outer"] if len(r) >= 2]
    if not outer:
        return None
    if len(rec["outer"]) == 1 and not rec["inner"] and len(rec["outer"][0]) >= 4:
        poly = shapely.polygons(geo.path_to_xy(rec["outer"][0]))
    else:  # multipolygon relation: assemble rings from member ways
        poly = shapely.union_all(shapely.polygonize(outer).geoms) if outer else None
        inner = [shapely.linestrings(geo.path_to_xy(r)) for r in rec["inner"] if len(r) >= 2]
        if poly is not None and inner:
            holes = shapely.polygonize(inner)
            poly = shapely.difference(poly, shapely.union_all(holes.geoms))
    if poly is None or poly.is_empty:
        return None
    if not poly.is_valid:
        poly = shapely.make_valid(poly)
    poly = shapely.get_parts(poly)
    poly = [p for p in poly if p.geom_type == "Polygon" and p.area >= 4]
    if not poly:
        return None
    return poly[0] if len(poly) == 1 else shapely.multipolygons(poly)


def load():
    ids, polys, heights, known, kinds = [], [], [], [], []
    for rec in osm.load_buildings():
        p = _polygon(rec)
        if p is None:
            continue
        ids.append(rec["id"])
        polys.append(p)
        known.append(rec["h"] is not None)
        heights.append(rec["h"] if rec["h"] is not None else DEFAULT_BUILDING_HEIGHT_M)
        kinds.append(rec.get("type") or "yes")
    return Buildings(ids, np.array(polys), np.array(heights, float), np.array(known), kinds)


@dataclass
class FrontRow:
    """Result of the ray casting."""
    # building index -> list of (segment index, facade distance m, depth m, ray origin, ray direction)
    by_building: dict
    n_rays: int
    n_hits: int


def first_row(segs, bld, log=print):
    origins, dirs, owner, side = [], [], [], []
    for i, s in enumerate(segs):
        if s.tunnel:
            continue
        for part in s.parts_xy():
            if len(part) < 2:
                continue
            pts, tan = geo.sample_along(part, RAY_STEP_M)
            nrm = geo.normals(tan)
            for sgn, name in ((1, "left"), (-1, "right")):
                origins.append(pts)
                dirs.append(nrm * sgn)
                owner += [i] * len(pts)
                side += [name] * len(pts)
    origins, dirs = np.vstack(origins), np.vstack(dirs)
    owner, side = np.array(owner), np.array(side)
    rays = geo.rays(origins, dirs, RAY_START_M, RAY_MAX_M + 80.0)  # long enough to measure depth
    ri, bi = bld.tree.query(rays, predicate="intersects")
    origin_pts = shapely.points(origins[:, 0], origins[:, 1])
    inter = shapely.intersection(rays[ri], bld.polys[bi])
    dist = shapely.distance(origin_pts[ri], inter)

    # first building per ray
    first = {}
    for k in np.argsort(dist):
        r = ri[k]
        if r not in first:
            first[r] = k
    facade = np.full(len(rays), np.nan)
    by_building = {}
    for r, k in first.items():
        d = float(dist[k])
        if d > RAY_MAX_M:
            continue
        facade[r] = max(d, MIN_FACADE_M)
        parts = shapely.get_parts(inter[k])
        part = parts[np.argmin(shapely.distance(origin_pts[r], parts))]
        depth = float(shapely.length(part))
        by_building.setdefault(int(bi[k]), []).append(
            (int(owner[r]), facade[r], depth, origins[r], dirs[r]))

    for i, s in enumerate(segs):
        sel = owner == i
        best = None
        for name in ("left", "right"):
            f = facade[sel & (side == name)]
            f = f[~np.isnan(f)]
            if len(f):
                med = float(np.median(f))
                if best is None or med < best[0]:
                    best = (med, name)
        if best is None:
            s.receiver_m, s.fronting, s.facade_side = RECEIVER_FALLBACK_M, False, ""
        else:
            s.receiver_m, s.fronting, s.facade_side = best[0], True, best[1]
    n_hits = int(np.sum(~np.isnan(facade)))
    log(f"Buildings: {len(rays)} rays, {n_hits} hit a first-row building; "
        f"{len(by_building)} first-row buildings; "
        f"{sum(s.fronting for s in segs)}/{len(segs)} segments have a facade within {RAY_MAX_M:.0f} m.")
    return FrontRow(by_building, len(rays), n_hits)
