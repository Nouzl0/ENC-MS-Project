"""Simulation of hourly noise on every segment: deterministic pass and Monte Carlo.

Deterministic: AADT x city profile -> vehicles per hour; RLS-90 emission at the
permitted speed; level at the segment's receiver (first-row facade).

Monte Carlo (long-term level uncertainty): the inputs of every segment are drawn
independently in each run, and the same random numbers are reused for every
scenario (common random numbers), so scenario differences are not blurred by
sampling noise:

* AADT: the published value is rounded to thousands -> +-500 uniform, times a
  log-normal error (MC_AADT_SIGMA) of the traffic census/model itself;
* shape of the day: a random mixture of the measured site profiles, with the
  night traffic scaled by a log-normal factor (MC_NIGHT_SIGMA), because the
  night share is not measured (the cameras undercount in darkness) and comes
  from the RLS-90 reference;
* heavy share: log-normal error (MC_HEAVY_SIGMA); at night an extra factor
  U(0.5, 1.5) because no sensor measures heavy vehicles at night;
* speed: relative normal error (MC_SPEED_SIGMA) of the effective speed;
* receiver distance: uniform +-MC_DISTANCE_SPREAD;
* model error: normal, MC_MODEL_SIGMA_DB, constant over the day.
"""
from dataclasses import dataclass, field, replace

import numpy as np

from . import noise
from .config import (LEGAL_DAY, LIMITS, MC_AADT_SIGMA, MC_DISTANCE_SPREAD, MC_HEAVY_SIGMA,
                     MC_MODEL_SIGMA_DB, MC_NIGHT_SIGMA, MC_RUNS, MC_SPEED_SIGMA, NIGHT, P_LIKELY,
                     P_UNLIKELY, PRIMARY_LIMIT, SEED)

NIGHT_MASK = np.isin(np.arange(24), NIGHT)


@dataclass
class Scenario:
    key: str
    name: str
    description: str = ""
    speed_cap: float | None = None  # all day, on segments with a limit <= cap_scope
    night_speed_cap: float | None = None  # 22-06 only, same scope
    cap_scope_kmh: float = 50.0
    heavy_factor: float = 1.0  # 0.5 = half of the heavy vehicles diverted
    surface_db: float = 0.0  # e.g. -2 dB for a noise-reducing surface
    volume_factor: float = 1.0

    def speeds(self, base):
        """(S, 24) speeds for base limits (S,)."""
        v = np.repeat(np.asarray(base, float)[:, None], 24, axis=1)
        scope = (np.asarray(base) <= self.cap_scope_kmh)[:, None]
        if self.speed_cap is not None:
            v = np.where(scope, np.minimum(v, self.speed_cap), v)
        if self.night_speed_cap is not None:
            v = np.where(scope & NIGHT_MASK[None, :], np.minimum(v, self.night_speed_cap), v)
        return v


SCENARIOS = [
    Scenario("baseline", "Current state", "Speed limits from OpenStreetMap, traffic of 2025."),
    Scenario("city30", "30 km/h on 50 km/h streets",
             "All day, on every street with a 50 km/h limit (arterials with higher limits unchanged).",
             speed_cap=30),
    Scenario("night30", "30 km/h at night",
             "22:00-06:00 on every street with a 50 km/h limit.", night_speed_cap=30),
    Scenario("heavy50", "Half of trucks and buses diverted", "Heavy-vehicle share halved on all streets.",
             heavy_factor=0.5),
    Scenario("surface", "Noise-reducing surface", "Thin noise-reducing asphalt layer, -2 dB on all streets.",
             surface_db=-2.0),
    Scenario("combined", "30 km/h at night + half of trucks diverted", "Combination of the two measures.",
             night_speed_cap=30, heavy_factor=0.5),
]


@dataclass
class Inputs:
    """Per-segment model inputs as arrays (built once from the segments)."""
    aadt: np.ndarray
    heavy: np.ndarray
    speed: np.ndarray
    surface_class: np.ndarray  # index into noise.SURFACE_CLASSES
    receiver: np.ndarray
    assessed: np.ndarray  # fronting and not in a tunnel: a protected facade exists
    tunnel: np.ndarray

    @classmethod
    def from_segments(cls, segs):
        return cls(
            aadt=np.array([s.aadt for s in segs]),
            heavy=np.array([s.heavy_pct for s in segs]),
            speed=np.array([s.speed_kmh for s in segs]),
            surface_class=np.array([noise.surface_class(s.surface) for s in segs]),
            receiver=np.array([s.receiver_m for s in segs]),
            assessed=np.array([s.fronting and not s.tunnel for s in segs]),
            tunnel=np.array([s.tunnel for s in segs]),
        )


def emission(inp, sc, profile, heavy_ratio):
    """(S, 24) emission level at 25 m for a scenario (deterministic)."""
    v = sc.speeds(inp.speed)
    vph = inp.aadt[:, None] * profile[None, :] * sc.volume_factor
    p = inp.heavy[:, None] * heavy_ratio[None, :] * sc.heavy_factor
    surf = noise.surface_correction(inp.surface_class[:, None], v)
    return noise.emission_lm25(vph, p, v, surf + sc.surface_db)


@dataclass
class Result:
    scenario: Scenario
    l25: np.ndarray  # (S, 24) emission at 25 m
    hourly: np.ndarray  # (S, 24) level at the receiver
    periods: dict  # name -> (S,)
    over_day: np.ndarray  # (S,) bool, L16 > day limit (assessed segments only)
    over_night: np.ndarray
    mc: dict = field(default_factory=dict)

    @property
    def over_any(self):
        return self.over_day | self.over_night


def deterministic(inp, sc, tm, limit=PRIMARY_LIMIT):
    l25 = emission(inp, sc, tm.profile, tm.heavy_ratio)
    hourly = l25 + noise.distance_correction(inp.receiver)[:, None]
    per = noise.period_levels(hourly)
    lim = LIMITS[limit]
    return Result(sc, l25, hourly, per,
                  inp.assessed & (per["L16"] > lim["day"]),
                  inp.assessed & (per["L8"] > lim["night"]))


class MonteCarlo:
    """Random inputs drawn once and reused for every scenario (common random numbers)."""

    def __init__(self, inp, tm, runs=MC_RUNS, seed=SEED):
        rng = np.random.default_rng(seed)
        n = len(inp.aadt)
        self.runs, self.inp = runs, inp
        shapes = tm.site_shapes
        k = len(shapes)
        # AADT: rounding to thousands + census/model error
        self.aadt = (inp.aadt[None, :] + rng.uniform(-500, 500, (runs, n))) \
            * rng.lognormal(0, MC_AADT_SIGMA, (runs, n))
        self.aadt = np.maximum(self.aadt, 100)
        # shape of the day: Dirichlet mixture of the measured sites, night share scaled
        self.mix = rng.dirichlet(np.ones(k), (runs, n)) if k > 1 else np.ones((runs, n, 1))
        self.night_f = rng.lognormal(0, MC_NIGHT_SIGMA, (runs, n))
        self.shapes = shapes
        self.heavy_f = rng.lognormal(0, MC_HEAVY_SIGMA, (runs, n))
        self.heavy_night = rng.uniform(0.5, 1.5, (runs, n))
        self.speed_f = np.clip(1 + MC_SPEED_SIGMA * rng.standard_normal((runs, n)), 0.6, 1.4)
        self.dist_f = rng.uniform(1 - MC_DISTANCE_SPREAD, 1 + MC_DISTANCE_SPREAD, (runs, n))
        self.model_db = MC_MODEL_SIGMA_DB * rng.standard_normal((runs, n))
        self.heavy_ratio = tm.heavy_ratio

    def run(self, sc, limit=PRIMARY_LIMIT, chunk=25):
        inp = self.inp
        lim = LIMITS[limit]
        base_v = sc.speeds(inp.speed)  # (S, 24)
        per_all = {k: [] for k in ("Ld", "Le", "Ln", "Lden", "L16", "L8")}
        hourly_all = []
        for r0 in range(0, self.runs, chunk):
            r = slice(r0, min(r0 + chunk, self.runs))
            shape = np.einsum("rsk,kh->rsh", self.mix[r], self.shapes)
            shape = shape * np.where(NIGHT_MASK, self.night_f[r][..., None], 1.0)
            shape = shape / shape.sum(axis=2, keepdims=True)
            vph = self.aadt[r][..., None] * shape * sc.volume_factor
            hm = np.where(NIGHT_MASK, self.heavy_night[r][..., None], 1.0) * self.heavy_ratio
            hm = hm / (hm * shape).sum(axis=2, keepdims=True)  # keep the daily heavy share
            p = inp.heavy[None, :, None] * self.heavy_f[r][..., None] * hm * sc.heavy_factor
            v = np.clip(base_v[None] * self.speed_f[r][..., None], 20, 140)
            surf = noise.surface_correction(inp.surface_class[None, :, None], v)
            l25 = noise.emission_lm25(vph, p, v, surf + sc.surface_db)
            lvl = l25 + noise.distance_correction(inp.receiver[None, :] * self.dist_f[r])[..., None] \
                + self.model_db[r][..., None]
            hourly_all.append(lvl.astype(np.float32))
            for k_, v_ in noise.period_levels(lvl).items():
                per_all[k_].append(v_)
        hourly = np.concatenate(hourly_all, axis=0)  # (R, S, 24)
        per = {k: np.concatenate(v, axis=0) for k, v in per_all.items()}  # (R, S)
        assessed = inp.assessed
        ex_day = (per["L16"] > lim["day"]) & assessed
        ex_night = (per["L8"] > lim["night"]) & assessed
        ex_any = ex_day | ex_night
        p_any = ex_any.mean(axis=0)
        q = np.percentile(hourly, [5, 50, 95], axis=0)
        return {
            "p_day": ex_day.mean(axis=0), "p_night": ex_night.mean(axis=0), "p_any": p_any,
            "cls": np.where(p_any >= P_LIKELY, "likely", np.where(p_any >= P_UNLIKELY, "possible", "unlikely")),
            "hourly_p05": q[0], "hourly_p50": q[1], "hourly_p95": q[2],
            "period_p05": {k: np.percentile(v, 5, axis=0) for k, v in per.items()},
            "period_p50": {k: np.percentile(v, 50, axis=0) for k, v in per.items()},
            "period_p95": {k: np.percentile(v, 95, axis=0) for k, v in per.items()},
            # number of segments over the limit in each run (its spread = uncertainty of the total)
            "count_any": ex_any.sum(axis=1), "count_day": ex_day.sum(axis=1),
            "count_night": ex_night.sum(axis=1),
        }


def run_all(inp, tm, scenarios=SCENARIOS, runs=MC_RUNS, seed=SEED, limit=PRIMARY_LIMIT, log=print):
    mc = MonteCarlo(inp, tm, runs, seed) if runs else None
    out = {}
    for sc in scenarios:
        res = deterministic(inp, sc, tm, limit)
        if mc:
            res.mc = mc.run(sc, limit)
        out[sc.key] = res
    log(f"Simulated {len(scenarios)} scenarios x {len(inp.aadt)} segments x 24 h"
        + (f", Monte Carlo {runs} runs." if runs else "."))
    return out


def with_limit(results, inp, limit):
    """Exceedance flags of existing results for another limit set (no re-simulation)."""
    lim = LIMITS[limit]
    out = {}
    for k, r in results.items():
        out[k] = replace(r, over_day=inp.assessed & (r.periods["L16"] > lim["day"]),
                         over_night=inp.assessed & (r.periods["L8"] > lim["night"]))
    return out


def legal_hours_over(hourly, limit=PRIMARY_LIMIT):
    """(S, 24) bool: hourly level above the limit of its period (diagnostic of *when*)."""
    lim = LIMITS[limit]
    thr = np.where(np.isin(np.arange(24), LEGAL_DAY), lim["day"], lim["night"])
    return hourly > thr[None, :]
