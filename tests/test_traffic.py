from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest

from enc_ms_project import traffic
from enc_ms_project.config import NIGHT
from enc_ms_project.sources.sensors import SensorSeries

SHAPE = np.array([1, 1, 1, 1, 2, 4, 8, 10, 9, 8, 8, 8, 8, 8, 9, 10, 10, 8, 6, 5, 4, 3, 2, 1], float)


def _series(key, start, days, scale=1.0, holes=(), outage=(), dark_blind=False):
    """Synthetic camera: counts follow SHAPE; a 'dark_blind' camera sees 2 % in dark hours."""
    s = SensorSeries(key, key, key, [key], 16.6, 49.2, {"auta"})
    for k in range(days):
        d = start + timedelta(days=k)
        f = 0.7 if traffic.day_type(d) != "working" else 1.0
        light = traffic.daylight_hours(d) if dark_blind else set(range(24))
        for h in range(24):
            if (d, h) in holes:
                continue
            n = SHAPE[h] * 20 * scale * f * (1.0 if h in light else 0.02)
            if d in outage:
                n *= 0.05
            s.hours[(d, h)] = [n, 0.0]
    return s


def test_calendar_helpers():
    assert traffic.easter_sunday(2025) == date(2025, 4, 20)
    assert traffic.easter_sunday(2026) == date(2026, 4, 5)
    assert traffic.dst_switch_days(2025) == {date(2025, 3, 30), date(2025, 10, 26)}
    assert traffic.day_type(date(2025, 5, 1)) == "sunday"  # Labour Day
    assert traffic.day_type(date(2025, 4, 21)) == "sunday"  # Easter Monday
    assert traffic.day_type(date(2025, 5, 3)) == "saturday"
    assert traffic.day_type(date(2025, 5, 5)) == "working"
    w = traffic.calendar_weights()
    assert sum(w.values()) == pytest.approx(1)
    assert 0.65 < w["working"] < 0.72


def test_sun_elevation_brno():
    noon_june = datetime(2025, 6, 21, 11, 0, tzinfo=UTC)  # 13:00 CEST, about solar noon
    assert traffic.sun_elevation(noon_june) == pytest.approx(90 - 49.2 + 23.44, abs=1.0)
    assert traffic.sun_elevation(datetime(2025, 6, 21, 23, 0, tzinfo=UTC)) < 0
    summer, winter = traffic.daylight_hours(date(2025, 6, 21)), traffic.daylight_hours(date(2025, 12, 21))
    assert {6, 12, 19} <= summer and 2 not in summer and 21 not in summer
    assert 12 in winter and 7 not in winter and 16 not in winter


def test_valid_days_drops_missing_reference_dst_and_outage():
    start = date(2025, 3, 3)
    hole_day, outage_day = date(2025, 3, 5), date(2025, 3, 12)
    s = _series("a", start, 35, holes={(hole_day, 11), (date(2025, 3, 6), 2)}, outage={outage_day})
    days, dropped = traffic.valid_days(s)
    assert hole_day not in days and outage_day not in days
    assert date(2025, 3, 6) in days  # a missing night hour does not matter
    assert date(2025, 3, 30) not in days  # daylight-saving switch
    assert dropped == {"reference hours 09-15 missing": 1, "daylight-saving switch": 1, "outage": 1}


def test_fill_night_hits_the_reference_share():
    r = SHAPE / SHAPE[9:16].mean()
    obs = list(range(6, 20))
    full = traffic.fill_night(np.where(np.isin(np.arange(24), obs), r, np.nan), obs, 0.084)
    assert full[obs] == pytest.approx(r[obs])
    share = full[NIGHT].sum() / full.sum()
    assert share == pytest.approx(0.084, abs=1e-4)
    assert full[3] == min(full[h] for h in range(20, 24)) or full[3] <= full[[0, 1, 2, 4, 5]].min()


def test_build_recovers_daylight_shape_from_a_blind_camera():
    a = _series("a", date(2025, 1, 1), 365, dark_blind=True)
    b = _series("b", date(2025, 1, 1), 365, scale=2.0, dark_blind=True)
    m = traffic.build([a, b])
    assert m.profile.sum() == pytest.approx(1)
    assert m.profile[NIGHT].sum() == pytest.approx(traffic.NIGHT_SHARE_REF, abs=0.003)
    # the measured daylight hours keep the true relative shape
    ratio = m.profile[8:18] / (SHAPE[8:18] / SHAPE[8:18].sum())
    assert ratio == pytest.approx(np.full(10, ratio.mean()), rel=0.01)
    assert m.day_factor["working"] > 1 > m.day_factor["sunday"]
    assert sum(m.weights[t] * m.day_factor[t] for t in traffic.DAY_TYPES) == pytest.approx(1, abs=0.01)
    assert m.heavy_ratio == pytest.approx(np.ones(24))


def test_daytime_stats_for_a_daylight_only_camera():
    cam = SensorSeries("cam", "cam", "cam", ["cam"], 16.6, 49.2, {"auta", "nákladní vozidla"})
    for k in range(10):
        d = date(2025, 4, 1) + timedelta(days=k)
        for h in range(6, 20):
            cam.hours[(d, h)] = [100.0, 10.0]
    dt = traffic.daytime_stats(cam)
    assert dt["coverage"][0] == 0 and dt["coverage"][12] == 1
    assert dt["heavy_pct"][12] == pytest.approx(10)
