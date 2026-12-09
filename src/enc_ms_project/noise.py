"""Road traffic noise model.

Emission: German RLS-90 ("Richtlinien für den Lärmschutz an Straßen", 1990).
The mean level Lm,E of one hour at 25 m from the road axis (receiver 2.25 m
high, free field) depends on the hourly traffic M, the heavy-vehicle share p
(> 2.8 t: trucks and buses) and the permitted speed v:

    Lm(25) = 37.3 + 10 lg[M (1 + 0.082 p)]
    D_v    = L_car - 37.3 + 10 lg[(100 + (10^(0.1 D) - 1) p) / (100 + 8.23 p)]
    L_car  = 27.7 + 10 lg[1 + (0.02 v_car)^3],  L_truck = 23.1 + 12.5 lg(v_truck),  D = L_truck - L_car
    Lm,E   = Lm(25) + D_v + D_StrO

Propagation (simplified): incoherent line source with cylindrical spreading,
-10 lg(d/25) for a long straight road; a finite straight piece seen under the
angle phi contributes the share phi/pi of a long road at the same perpendicular
distance. No ground, air absorption or reflections. Buildings shield by
diffraction over the roof (Maekawa / ISO 9613-2 style).

All functions accept numpy arrays.
"""
import numpy as np

from .config import (BARRIER_FREQ_HZ, BARRIER_MAX_DB, DAY, EVENING, LEGAL_DAY, NIGHT, RECEIVER_HEIGHT_M,
                     SOURCE_HEIGHT_M)

REF_DISTANCE_M = 25.0
SPEED_OF_SOUND = 343.0

# RLS-90 table 4, surface correction D_StrO in dB at a permitted speed of 30 / 40 / >=50 km/h.
SURFACE_CLASSES = ("asphalt", "concrete", "even_paving", "other_paving")
_SURFACE_TABLE = np.array([
    (0.0, 0.0, 0.0),  # asphalt
    (1.0, 1.5, 2.0),  # concrete or grooved mastic asphalt
    (2.0, 2.5, 3.0),  # paving with an even surface
    (3.0, 4.5, 6.0),  # other paving (setts, cobblestones)
])
_OSM_SURFACE = {
    "asphalt": "asphalt", "concrete": "concrete", "concrete:plates": "concrete",
    "concrete:lanes": "concrete", "paving_stones": "even_paving", "paved": "asphalt",
    "sett": "other_paving", "cobblestone": "other_paving", "unhewn_cobblestone": "other_paving",
}


def surface_class(osm_surface):
    """Index into SURFACE_CLASSES for an OSM `surface` value (unknown surfaces count as asphalt)."""
    return SURFACE_CLASSES.index(_OSM_SURFACE.get((osm_surface or "").strip(), "asphalt"))


def surface_correction(surface_class, speed_kmh):
    """D_StrO in dB for surface class indices and permitted speeds (numpy arrays broadcast)."""
    column = np.where(np.asarray(speed_kmh) < 35, 0, np.where(np.asarray(speed_kmh) < 45, 1, 2))
    return _SURFACE_TABLE[surface_class, column]


def emission_lm25(vehicles_per_hour, heavy_pct, speed_kmh=50.0, surface_db=0.0):
    """Mean level Lm,E of an hour at 25 m from the road, dB(A) (RLS-90)."""
    m = np.maximum(vehicles_per_hour, 0.1)
    p = np.clip(heavy_pct, 0.0, 100.0)
    v_car = np.clip(speed_kmh, 30.0, 130.0)
    v_truck = np.clip(speed_kmh, 30.0, 80.0)
    lm25 = 37.3 + 10 * np.log10(m * (1 + 0.082 * p))
    l_car = 27.7 + 10 * np.log10(1 + (0.02 * v_car) ** 3)
    l_truck = 23.1 + 12.5 * np.log10(v_truck)
    d = l_truck - l_car
    d_v = l_car - 37.3 + 10 * np.log10((100 + (10 ** (0.1 * d) - 1) * p) / (100 + 8.23 * p))
    return lm25 + d_v + surface_db


def distance_correction(distance_m):
    """Long straight road: level at distance d relative to the level at 25 m."""
    return -10 * np.log10(np.maximum(distance_m, 1.0) / REF_DISTANCE_M)


def piece_gain(px, py, ax, ay, bx, by, min_d=5.0):
    """Energy factor G of a straight road piece a-b seen from receivers p.

    The intensity of the piece relative to the 25 m emission level is
    G = 25 * phi / (pi * d), where d is the perpendicular distance from the
    receiver to the line through the piece and phi the angle under which the
    piece is seen. An infinite line gives phi = pi, i.e. 25/d.
    """
    ux, uy = bx - ax, by - ay
    length = np.hypot(ux, uy)
    length = np.where(length < 1e-9, 1e-9, length)
    ux, uy = ux / length, uy / length
    rx, ry = px - ax, py - ay
    along = rx * ux + ry * uy  # coordinate of p along the line, from a
    d = np.maximum(np.abs(rx * uy - ry * ux), min_d)
    phi = np.arctan2(length - along, d) + np.arctan2(along, d)
    return REF_DISTANCE_M * phi / (np.pi * d)


def energy(levels):
    return 10 ** (0.1 * np.asarray(levels))


def to_db(e):
    return 10 * np.log10(np.maximum(e, 1e-12))


def leq(levels, axis=-1):
    """Energy average of levels along an axis."""
    return to_db(np.mean(energy(levels), axis=axis))


def period_levels(hourly):
    """Period indicators from 24 hourly levels (last axis = hour of day)."""
    h = np.asarray(hourly)
    ld, le, ln = leq(h[..., DAY]), leq(h[..., EVENING]), leq(h[..., NIGHT])
    lden = to_db((12 * energy(ld) + 4 * energy(le + 5) + 8 * energy(ln + 10)) / 24)
    return {"Ld": ld, "Le": le, "Ln": ln, "Lden": lden,
            "L16": leq(h[..., LEGAL_DAY]), "L8": ln}


def path_difference(a, w, b, height, hs=SOURCE_HEIGHT_M, hr=RECEIVER_HEIGHT_M):
    """Detour of the path over a thick barrier (building) of width w and height `height`.

    a: horizontal distance source -> near edge, w: thickness, b: far edge -> receiver.
    Negative when the top is below the line of sight (receiver in the bright zone).
    """
    a, w, b, height = (np.asarray(x, float) for x in (a, w, b, height))
    over = np.hypot(a, height - hs) + w + np.hypot(b, height - hr)
    total = a + w + b
    direct = np.hypot(total, hr - hs)
    los = np.maximum(hs + (hr - hs) * a / total, hs + (hr - hs) * (a + w) / total)
    return np.where(height >= los, 1.0, -1.0) * (over - direct)


def barrier_attenuation(delta_m, freq_hz=BARRIER_FREQ_HZ, cap=BARRIER_MAX_DB):
    """Maekawa: A = 10 lg(3 + 20 N), N = 2 delta / lambda, capped; 0 if the line of sight is free."""
    n = 2 * np.asarray(delta_m) * freq_hz / SPEED_OF_SOUND
    a = 10 * np.log10(3 + 20 * np.maximum(n, 0))
    return np.where(np.asarray(delta_m) > 0, np.minimum(a, cap), 0.0)
