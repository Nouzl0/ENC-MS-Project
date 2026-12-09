"""Give every BKOM segment a street name, road class, speed limit and surface from OpenStreetMap.

Each segment is sampled at 25, 50 and 75 % of its length. A sample matches the
nearest OSM road within 20 m whose direction differs by less than 30 degrees
(so crossing streets are not picked). The way matched most often wins.

Speed limits: the OSM `maxspeed` tag; without it the Czech defaults in a
built-up area (50 km/h, 80 km/h on motorways and expressways, Act 361/2000 Sb.).
"""
import re
import unicodedata
from collections import Counter

import numpy as np
import shapely

from . import geo
from .sources import osm

MATCH_M = 20.0
MAX_ANGLE = 30.0
_ZONE = {"CZ:urban": 50, "CZ:rural": 90, "CZ:motorway": 130, "CZ:trunk": 110, "none": 130,
         "walk": 20, "CZ:living_street": 20}
_CLASS_DEFAULT = {"motorway": 80, "motorway_link": 80, "trunk": 80, "trunk_link": 80,
                  "living_street": 20}


def parse_speed(tags):
    """Speed limit in km/h from OSM tags, or None."""
    vals = []
    for key in ("maxspeed", "maxspeed:forward", "maxspeed:backward"):
        v = tags.get(key)
        if not v:
            continue
        v = v.split(";")[0].strip()
        if v in _ZONE:
            vals.append(_ZONE[v])
        else:
            m = re.match(r"^(\d+)", v)
            if m:
                vals.append(int(m.group(1)) * (1.609 if "mph" in v else 1))
        if key == "maxspeed" and vals:
            break
    return float(max(vals)) if vals else None


def street_name(tags):
    """OSM name, else the road number (Czech style: 42 -> I/42, 602 -> II/602)."""
    if tags.get("name"):
        return tags["name"]
    ref = (tags.get("ref") or "").split(";")[0].strip()
    if ref.isdigit():
        return {1: "I/", 2: "I/", 3: "II/", 4: "III/"}.get(len(ref), "") + ref
    return ref


def enrich(segs, log=print):
    roads = osm.load_roads()
    lines = np.array([shapely.linestrings(geo.path_to_xy(r["path"])) for r in roads])
    tree = shapely.STRtree(lines)

    fracs = (0.25, 0.5, 0.75)
    pts, tans, owner = [], [], []
    for i, s in enumerate(segs):
        for f in fracs:
            p, t = geo.point_at_fraction(s.xy, f)
            pts.append(p)
            tans.append(t)
            owner.append(i)
    pts, tans, owner = np.array(pts), np.array(tans), np.array(owner)
    geoms = shapely.points(pts[:, 0], pts[:, 1])
    pi, ri = tree.query(geoms, predicate="dwithin", distance=MATCH_M)

    dist = shapely.distance(geoms[pi], lines[ri])
    s_at = shapely.line_locate_point(lines[ri], geoms[pi])
    a = shapely.get_coordinates(shapely.line_interpolate_point(lines[ri], np.maximum(s_at - 3, 0)))
    b = shapely.get_coordinates(shapely.line_interpolate_point(lines[ri], s_at + 3))
    road_dir = np.degrees(np.arctan2(b[:, 0] - a[:, 0], b[:, 1] - a[:, 1])) % 180
    seg_dir = np.degrees(np.arctan2(tans[pi, 0], tans[pi, 1])) % 180
    diff = np.abs(road_dir - seg_dir) % 180
    diff = np.minimum(diff, 180 - diff)
    ok = diff < MAX_ANGLE

    best = {}  # sample -> (distance, road index)
    for p, r, d in zip(pi[ok], ri[ok], dist[ok]):
        if p not in best or d < best[p][0]:
            best[p] = (d, r)

    per_seg = {}
    for p, (_, r) in best.items():
        per_seg.setdefault(owner[p], []).append(r)

    matched = 0
    for i, s in enumerate(segs):
        rs = per_seg.get(i)
        if not rs:
            s.speed_kmh, s.speed_source = 50.0, "default"
            continue
        matched += 1
        r = Counter(rs).most_common(1)[0][0]
        tags = roads[r]["tags"]
        names = Counter(street_name(roads[x]["tags"]) for x in rs if street_name(roads[x]["tags"]))
        s.name = names.most_common(1)[0][0] if names else ""
        s.highway = tags.get("highway", "")
        s.surface = tags.get("surface", "")
        # a tunnel segment is silent at the surface: most of its samples matched a tunnel way,
        # or the street itself is a named tunnel (e.g. "Královopolský tunel")
        in_tunnel = sum(roads[x]["tags"].get("tunnel") in ("yes", "covered") for x in rs)
        s.tunnel = in_tunnel * 2 > len(rs) or "tunel" in s.name.lower()
        v = parse_speed(tags)
        if v is not None:
            s.speed_kmh, s.speed_source = v, "osm"
        else:
            s.speed_kmh, s.speed_source = float(_CLASS_DEFAULT.get(s.highway, 50)), "osm-default"
    log(f"OSM: {matched}/{len(segs)} segments matched "
        f"({sum(1 for s in segs if s.name)} with a name, "
        f"{sum(1 for s in segs if s.speed_source == 'osm')} with a maxspeed tag, "
        f"{sum(1 for s in segs if s.tunnel)} in tunnels).")
    return segs


def street_key(name):
    """Twin id for a street name (ASCII, as required for $dtId readability)."""
    a = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return "street-" + re.sub(r"[^A-Za-z0-9]+", "-", a).strip("-").lower()
