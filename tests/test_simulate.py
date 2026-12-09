import numpy as np
import pytest

from enc_ms_project import simulate
from enc_ms_project.traffic import SeriesProfile, TrafficModel


def _model():
    a = np.array([1, 1, 1, 1, 2, 4, 8, 10, 9, 8, 8, 8, 8, 8, 9, 10, 10, 8, 6, 5, 4, 3, 2, 1], float)
    b = np.roll(a, 1)
    shapes = [a / a.sum(), b / b.sum()]
    series = [SeriesProfile(k, k, None, None, False, {}, {}, {}, {}, annual_total=1000, annual_shape=s, usable=True)
              for k, s in zip("ab", shapes)]
    prof = np.mean(shapes, axis=0)
    return TrafficModel(prof / prof.sum(), {}, {}, np.ones(24), series)


def _inputs(n=6):
    return simulate.Inputs(
        aadt=np.linspace(5000, 40000, n), heavy=np.full(n, 10.0), speed=np.array([50, 50, 50, 50, 60, 80.0])[:n],
        surface_class=np.zeros(n, int), receiver=np.full(n, 12.0), assessed=np.ones(n, bool),
        tunnel=np.zeros(n, bool))


def test_deterministic_levels_and_measures():
    tm, inp = _model(), _inputs()
    sc = {s.key: s for s in simulate.SCENARIOS}
    base = simulate.deterministic(inp, sc["baseline"], tm)
    assert base.hourly.shape == (6, 24)
    assert np.all(np.diff(base.periods["Lden"][:4]) > 0)  # more traffic, more noise
    for key in ("city30", "heavy50", "surface", "combined"):
        r = simulate.deterministic(inp, sc[key], tm)
        assert np.all(r.periods["Lden"] <= base.periods["Lden"] + 1e-9)
    # 30 km/h applies only to 50 km/h streets
    r = simulate.deterministic(inp, sc["city30"], tm)
    assert r.periods["Lden"][5] == pytest.approx(base.periods["Lden"][5])
    # night cap leaves the day untouched
    r = simulate.deterministic(inp, sc["night30"], tm)
    assert r.hourly[:, 12] == pytest.approx(base.hourly[:, 12])
    assert np.all(r.hourly[:4, 2] < base.hourly[:4, 2])


def test_not_assessed_segments_never_exceed():
    tm, inp = _model(), _inputs()
    inp.assessed[:] = False
    r = simulate.deterministic(inp, simulate.SCENARIOS[0], tm, limit="post2000")
    assert not r.over_any.any()


def test_monte_carlo_reproducible_and_consistent():
    tm, inp = _model(), _inputs()
    sc = simulate.SCENARIOS[0]
    m1 = simulate.MonteCarlo(inp, tm, runs=300, seed=7).run(sc)
    m2 = simulate.MonteCarlo(inp, tm, runs=300, seed=7).run(sc)
    assert m1["p_any"] == pytest.approx(m2["p_any"])
    assert np.all(m1["hourly_p05"] <= m1["hourly_p50"]) and np.all(m1["hourly_p50"] <= m1["hourly_p95"])
    det = simulate.deterministic(inp, sc, tm)
    # the median of the simulated Lden is close to the deterministic estimate
    assert np.abs(m1["period_p50"]["Lden"] - det.periods["Lden"]).max() < 0.8
    assert np.all((m1["p_any"] >= 0) & (m1["p_any"] <= 1))
    assert len(m1["count_any"]) == 300


def test_legal_hours_over():
    h = np.full((1, 24), 55.0)
    assert not simulate.legal_hours_over(h, "pre2001").any()  # 68 / 58 dB
    over = simulate.legal_hours_over(h, "post2000")[0]  # 60 / 50 dB: only the night hours
    assert np.flatnonzero(over).tolist() == [0, 1, 2, 3, 4, 5, 22, 23]


def test_common_random_numbers_make_measures_monotone():
    tm, inp = _model(), _inputs()
    mc = simulate.MonteCarlo(inp, tm, runs=200, seed=1)
    sc = {s.key: s for s in simulate.SCENARIOS}
    base, heavy = mc.run(sc["baseline"]), mc.run(sc["heavy50"])
    assert np.all(heavy["count_any"] <= base["count_any"])
