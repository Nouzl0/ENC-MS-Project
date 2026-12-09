"""Geometry helpers.

All metric work is done in a local equirectangular projection centred on Brno
(x = east, y = north, metres). Over the ~20 km of the city its scale error is
below 0.2 %, which is far below the other uncertainties of the model.
"""
from math import cos, radians

import numpy as np
import shapely

from .config import LAT0, LON0

_PHI = radians(LAT0)
M_PER_DEG_LAT = 111132.954 - 559.822 * cos(2 * _PHI) + 1.175 * cos(4 * _PHI)
M_PER_DEG_LON = 111412.84 * cos(_PHI) - 93.5 * cos(3 * _PHI)


def to_xy(lon, lat):
    """WGS 84 degrees -> local metres. Works on scalars and numpy arrays."""
    return ((np.asarray(lon) - LON0) * M_PER_DEG_LON, (np.asarray(lat) - LAT0) * M_PER_DEG_LAT)


def to_lonlat(x, y):
    return (np.asarray(x) / M_PER_DEG_LON + LON0, np.asarray(y) / M_PER_DEG_LAT + LAT0)


def path_to_xy(path):
    """[[lon, lat], ...] -> (n, 2) array of local metres."""
    a = np.asarray(path, dtype=float)
    x, y = to_xy(a[:, 0], a[:, 1])
    return np.column_stack([x, y])


def deg_lengths(lat):
    """Metres per degree of latitude and longitude on the WGS 84 ellipsoid at a latitude."""
    phi = np.radians(lat)
    return (111132.954 - 559.822 * np.cos(2 * phi) + 1.175 * np.cos(4 * phi),
            111412.84 * np.cos(phi) - 93.5 * np.cos(3 * phi))


def geodesic_length_m(path):
    """Length of a WGS 84 polyline in metres (ellipsoidal, per piece at its mid-latitude).

    Used instead of the layer's Shape__Length, which is measured in Web Mercator and
    is about 1.5 times too long at Brno's latitude.
    """
    a = np.asarray(path, dtype=float)
    if len(a) < 2:
        return 0.0
    k_lat, k_lon = deg_lengths((a[1:, 1] + a[:-1, 1]) / 2)
    return float(np.hypot(np.diff(a[:, 0]) * k_lon, np.diff(a[:, 1]) * k_lat).sum())


def sample_along(xy, step, min_samples=1):
    """Points every `step` metres along a polyline (centred), with unit tangents.

    Returns (points (k, 2), tangents (k, 2)). Short lines get `min_samples` points.
    """
    xy = np.asarray(xy, dtype=float)
    seg = np.diff(xy, axis=0)
    seg_len = np.hypot(seg[:, 0], seg[:, 1])
    keep = seg_len > 1e-9
    xy0, seg, seg_len = xy[:-1][keep], seg[keep], seg_len[keep]
    if len(seg_len) == 0:
        return xy[:1], np.array([[1.0, 0.0]])
    total = seg_len.sum()
    k = max(min_samples, int(total // step))
    stations = (np.arange(k) + 0.5) * total / k
    cum = np.concatenate([[0], np.cumsum(seg_len)])
    idx = np.clip(np.searchsorted(cum, stations, side="right") - 1, 0, len(seg_len) - 1)
    t = (stations - cum[idx]) / seg_len[idx]
    pts = xy0[idx] + seg[idx] * t[:, None]
    tang = seg[idx] / seg_len[idx][:, None]
    return pts, tang


def point_at_fraction(xy, frac):
    """Point and unit tangent at a fraction (0..1) of the polyline length."""
    xy = np.asarray(xy, dtype=float)
    seg = np.diff(xy, axis=0)
    seg_len = np.hypot(seg[:, 0], seg[:, 1])
    cum = np.concatenate([[0], np.cumsum(seg_len)])
    s = frac * cum[-1]
    i = int(np.clip(np.searchsorted(cum, s, side="right") - 1, 0, len(seg_len) - 1))
    if seg_len[i] == 0:
        return xy[i], np.array([1.0, 0.0])
    t = (s - cum[i]) / seg_len[i]
    return xy[i] + seg[i] * t, seg[i] / seg_len[i]


def normals(tangents):
    """Left-hand unit normals of unit tangents."""
    t = np.asarray(tangents)
    return np.column_stack([-t[:, 1], t[:, 0]])


def rays(origins, directions, start, end):
    """Shapely LineStrings from origin + start*dir to origin + end*dir."""
    o, d = np.asarray(origins), np.asarray(directions)
    a, b = o + d * start, o + d * end
    coords = np.stack([a, b], axis=1)
    return shapely.linestrings(coords)
