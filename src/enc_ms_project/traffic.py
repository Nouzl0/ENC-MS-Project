"""Traffic model: annual average daily traffic (AADT) -> traffic in every hour of the day.

The BKOM layer gives one number per street (AADT) and the heavy share. The
shape of the day is borrowed from the city's hourly vehicle sensors. All of
them are cameras, and they undercount in darkness: at Milady Horákové the
19:00 count is 87 % of the 13:00 count in June but 1.5 % in January. The
profile is therefore built only from hours measured in daylight:

1. Days without all reference hours 09:00-15:00, the two daylight-saving switch
   days and outage days are dropped.
2. For every hour h, r_h = sum of counts in h / sum of the same days' mean
   09-15 count, over the days on which the sun is at least DAYLIGHT_ELEV
   above the horizon for the whole hour (ratio of sums, per day type).
3. Hours that are never in daylight (the night) are not measured at all.
   Their total share comes from the RLS-90 reference for municipal streets
   (night traffic 0.011 x AADT per hour, day 0.06 x AADT per hour, i.e. 8.4 %
   of the day in 22-06); inside the night the profile is interpolated in log
   space between the last evening and the first morning hour, with its
   minimum at 03:00. Only the period totals affect LAeq,8h and Lden.
4. Day types (working day, Saturday, Sunday/holiday) are weighted by their
   share of the calendar; the city profile is the mean of the series.

The heavy share is kept at the published daily value in every hour (r_h = 1);
only daylight cameras classify vehicles (see `daytime_stats`), and the night
heavy share is an uncertainty of the Monte Carlo simulation.
"""
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from math import acos, cos, degrees, pi, radians, sin
from zoneinfo import ZoneInfo

import numpy as np

from . import geo
from .config import LAT0, LON0, NIGHT

DAY_TYPES = ("working", "saturday", "sunday")
REF_HOURS = list(range(9, 15))  # 09:00-15:00, in daylight in Brno all year (sun >= 6 deg)
DAYLIGHT_ELEV = 3.0  # degrees; the sun must be this high for the whole hour
MIN_OBS = 15  # days needed to estimate an hour
MIN_DAYS_PER_TYPE = 5
NIGHT_MIN_HOUR = 3
# RLS-90 table 3, municipal streets (Gemeindestraßen): hourly traffic 0.06 x DTV by day (06-22) and
# 0.011 x DTV by night (22-06) -> night share 8 x 0.011 / (16 x 0.06 + 8 x 0.011)
NIGHT_SHARE_REF = 8 * 0.011 / (16 * 0.06 + 8 * 0.011)
TZ = ZoneInfo("Europe/Prague")


def easter_sunday(y):
    """Anonymous Gregorian algorithm."""
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month = (h + l_ - 7 * m + 114) // 31
    day = ((h + l_ - 7 * m + 114) % 31) + 1
    return date(y, month, day)


def czech_holidays(y):
    fixed = [(1, 1), (5, 1), (5, 8), (7, 5), (7, 6), (9, 28), (10, 28), (11, 17), (12, 24), (12, 25), (12, 26)]
    e = easter_sunday(y)
    return {date(y, m, d) for m, d in fixed} | {e - timedelta(days=2), e + timedelta(days=1)}


def _last_sunday(y, month):
    d = date(y, month + 1, 1) - timedelta(days=1)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def dst_switch_days(y):
    return {_last_sunday(y, 3), _last_sunday(y, 10)}


def day_type(d):
    if d in czech_holidays(d.year) or d.weekday() == 6:
        return "sunday"
    return "saturday" if d.weekday() == 5 else "working"


def calendar_weights(years=(2025, 2026)):
    """Share of working days, Saturdays and Sundays/holidays in the calendar."""
    c = Counter()
    for y in years:
        d = date(y, 1, 1)
        while d.year == y:
            c[day_type(d)] += 1
            d += timedelta(days=1)
    n = sum(c.values())
    return {t: c[t] / n for t in DAY_TYPES}


def sun_elevation(t_utc, lat=LAT0, lon=LON0):
    """Solar elevation in degrees (NOAA approximation, about 0.5 degree accurate)."""
    n = t_utc.timetuple().tm_yday
    hour = t_utc.hour + t_utc.minute / 60
    g = 2 * pi / 365 * (n - 1 + (hour - 12) / 24)
    decl = (0.006918 - 0.399912 * cos(g) + 0.070257 * sin(g) - 0.006758 * cos(2 * g)
            + 0.000907 * sin(2 * g) - 0.002697 * cos(3 * g) + 0.00148 * sin(3 * g))
    eqtime = 229.18 * (0.000075 + 0.001868 * cos(g) - 0.032077 * sin(g) - 0.014615 * cos(2 * g)
                       - 0.040849 * sin(2 * g))
    tst = hour * 60 + eqtime + 4 * lon
    ha = radians(tst / 4 - 180)
    phi = radians(lat)
    c = sin(phi) * sin(decl) + cos(phi) * cos(decl) * cos(ha)
    return 90 - degrees(acos(max(-1.0, min(1.0, c))))


def daylight_hours(d):
    """Hours of a local date during which the sun stays above DAYLIGHT_ELEV."""
    out = set()
    for h in range(24):
        t0 = datetime(d.year, d.month, d.day, h, tzinfo=TZ).astimezone(UTC)
        t1 = t0 + timedelta(hours=1)
        if min(sun_elevation(t0), sun_elevation(t1)) >= DAYLIGHT_ELEV:
            out.add(h)
    return out


def fill_night(r, observed, night_share=NIGHT_SHARE_REF):
    """Complete an hourly ratio vector whose unobserved hours form one run around midnight.

    The unobserved hours are interpolated in log space from the last observed
    evening hour down to a minimum at NIGHT_MIN_HOUR and up to the first observed
    morning hour; the minimum is chosen so that hours 22-06 carry `night_share`
    of the day. Returns the completed vector (not normalised).
    """
    r = np.array(r, float)
    obs = sorted(observed)
    if len(obs) == 24:
        return r
    # unobserved run: from the hour after the last evening observation to the first morning one
    first_m = min(h for h in obs if h < 12)
    last_e = max(h for h in obs if h >= 12)
    run = [(last_e + 1 + k) % 24 for k in range((first_m - last_e - 1) % 24)]
    lo_end, hi_end = np.log(r[last_e]), np.log(r[first_m])
    pos_min = run.index(NIGHT_MIN_HOUR) if NIGHT_MIN_HOUR in run else len(run) // 2

    def fill(log_min):
        out = r.copy()
        n = len(run)
        for k, h in enumerate(run):
            if k <= pos_min:
                x = (k + 1) / (pos_min + 1)
                out[h] = np.exp(lo_end + (log_min - lo_end) * x)
            else:
                x = (k - pos_min) / (n - pos_min)
                out[h] = np.exp(log_min + (hi_end - log_min) * x)
        return out

    def share(log_min):
        f = fill(log_min)
        return f[NIGHT].sum() / f.sum()

    a, b = np.log(1e-4), min(lo_end, hi_end)
    if share(b) <= night_share:  # cannot reach the target with a dip: take the flattest night
        return fill(b)
    if share(a) >= night_share:
        return fill(a)
    for _ in range(60):
        m = (a + b) / 2
        a, b = (m, b) if share(m) < night_share else (a, m)
    return fill((a + b) / 2)


@dataclass
class SeriesProfile:
    key: str
    name: str
    lon: float | None
    lat: float | None
    has_heavy: bool
    n_days: dict  # day type -> number of valid days
    n_dropped: dict  # reason -> days dropped
    mean_ref: dict  # day type -> mean count per reference hour (09-15)
    shape: dict  # day type -> (24,) completed hourly share
    observed: dict = field(default_factory=dict)  # day type -> hours estimated from daylight data
    annual_total: float = 0.0  # estimated mean vehicles per day (with the reference night)
    annual_shape: np.ndarray = None
    usable: bool = False


@dataclass
class TrafficModel:
    profile: np.ndarray  # (24,) annual-average day, sums to 1
    profiles: dict  # day type -> (24,)
    day_factor: dict  # day type -> daily traffic relative to AADT
    heavy_ratio: np.ndarray  # (24,) multiplier of the daily heavy share
    series: list = field(default_factory=list)
    weights: dict = field(default_factory=dict)
    daytime: dict = field(default_factory=dict)  # series key -> daytime_stats()
    observed_hours: list = field(default_factory=list)  # hours measured in daylight (city profile)
    night_share: float = NIGHT_SHARE_REF

    @property
    def site_shapes(self):
        return np.array([s.annual_shape for s in self.series if s.usable])


def valid_days(s):
    """{date: {hour: count}} of days usable for the profile, and a Counter of dropped days."""
    by_day = {}
    for (d, h), (tot, _) in s.hours.items():
        by_day.setdefault(d, {})[h] = tot
    days, dropped = {}, Counter()
    for d, hrs in by_day.items():
        if d in dst_switch_days(d.year):
            dropped["daylight-saving switch"] += 1
        elif not all(h in hrs for h in REF_HOURS):
            dropped["reference hours 09-15 missing"] += 1
        else:
            days[d] = hrs
    for t in DAY_TYPES:
        ds = [d for d in days if day_type(d) == t]
        if not ds:
            continue
        refs = np.array([np.mean([days[d][h] for h in REF_HOURS]) for d in ds])
        med = np.median(refs)
        for d, ref in zip(ds, refs):
            if ref < 0.3 * med or any(days[d][h] == 0 for h in REF_HOURS):
                dropped["outage"] += 1
                del days[d]
    return days, dropped


def profile_series(s, weights, night_share=NIGHT_SHARE_REF):
    days, dropped = valid_days(s)
    light = {d: daylight_hours(d) for d in days}
    n_days, mean_ref, shape, observed = {}, {}, {}, {}
    for t in DAY_TYPES:
        ds = [d for d in days if day_type(d) == t]
        n_days[t] = len(ds)
        if len(ds) < MIN_DAYS_PER_TYPE:
            continue
        refs = {d: np.mean([days[d][h] for h in REF_HOURS]) for d in ds}
        mean_ref[t] = float(np.mean(list(refs.values())))
        r = np.full(24, np.nan)
        obs = []
        for h in range(24):
            use = [d for d in ds if h in light[d] and h in days[d]]
            if len(use) >= MIN_OBS:
                r[h] = sum(days[d][h] for d in use) / sum(refs[d] for d in use)
                obs.append(h)
        if not all(h in obs for h in range(7, 18)):  # the rest is filled around midnight
            continue
        full = fill_night(r, obs, night_share)
        shape[t] = full / full.sum()
        observed[t] = obs
        mean_ref[t] = mean_ref[t] * full.sum()  # -> mean vehicles per day of this type
    p = SeriesProfile(s.key, s.name, s.lon, s.lat, s.has_heavy, n_days, dict(dropped), mean_ref, shape, observed)
    p.usable = all(t in shape for t in DAY_TYPES)
    if p.usable:
        hourly = sum(weights[t] * mean_ref[t] * shape[t] for t in DAY_TYPES)
        p.annual_total = float(hourly.sum())
        p.annual_shape = hourly / p.annual_total
    return p


def build(series, night_share=NIGHT_SHARE_REF):
    """Traffic model from the vehicle sensor series (see sources.sensors)."""
    weights = calendar_weights()
    profs = [profile_series(s, weights, night_share) for s in series]
    usable = [p for p in profs if p.usable]
    if not usable:
        raise RuntimeError("No sensor series with enough daylight observations.")
    profile = np.mean([p.annual_shape for p in usable], axis=0)
    profiles = {t: np.mean([p.shape[t] for p in usable], axis=0) for t in DAY_TYPES}
    day_factor = {t: float(np.mean([p.mean_ref[t] / p.annual_total for p in usable])) for t in DAY_TYPES}
    observed = sorted(set.intersection(*(set(p.observed["working"]) for p in usable)))
    model = TrafficModel(profile / profile.sum(), {t: v / v.sum() for t, v in profiles.items()},
                         day_factor, np.ones(24), profs, weights, observed_hours=observed,
                         night_share=night_share)
    model.daytime = {s.key: daytime_stats(s) for s in series}
    return model


def daytime_stats(s):
    """Per hour: share of days measured, mean count when measured, heavy share % (NaN if unknown)."""
    days = {d for d, _ in s.hours}
    present = np.zeros(24)
    total = np.zeros(24)
    heavy = np.zeros(24)
    for (_, h), (t, hv) in s.hours.items():
        present[h] += 1
        total[h] += t
        heavy[h] += hv
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(present > 0, total / np.maximum(present, 1), np.nan)
        heavy_pct = np.where(total > 0, 100 * heavy / total, np.nan) if s.has_heavy else np.full(24, np.nan)
    return {"name": s.name, "coverage": present / max(len(days), 1), "mean": mean,
            "heavy_pct": heavy_pct, "has_heavy": s.has_heavy, "n_days": len(days)}


def match_sensors(model, segs, max_m=60.0):
    """{series key: (segment, distance m)} for every located sensor series."""
    out = {}
    for p in model.series:
        if p.lon is None:
            continue
        px, py = geo.to_xy(p.lon, p.lat)
        best = None
        for s in segs:
            a, b = s.xy[:-1], s.xy[1:]
            ab = b - a
            t = np.clip(((px - a[:, 0]) * ab[:, 0] + (py - a[:, 1]) * ab[:, 1])
                        / np.maximum((ab ** 2).sum(axis=1), 1e-9), 0, 1)
            q = a + ab * t[:, None]
            d = float(np.hypot(q[:, 0] - px, q[:, 1] - py).min())
            if best is None or d < best[1]:
                best = (s, d)
        if best and best[1] <= max_m:
            out[p.key] = best
    return out
