import numpy as np
import pytest

from enc_ms_project import noise


def test_rls90_hand_computed_value():
    # M = 1000 veh/h, p = 10 %, v = 50 km/h, computed by hand from the RLS-90 formulas:
    # Lm25 = 37.3 + 10 lg(1820) = 69.901; L_car = 30.710; L_truck = 44.337; D_v = -4.139
    assert noise.emission_lm25(1000, 10, 50) == pytest.approx(65.76, abs=0.02)


def test_rls90_reference_speed_without_trucks():
    # at 100 km/h and p = 0 the speed correction is almost zero (27.7 + 10 lg 9 - 37.3 = -0.058)
    assert noise.emission_lm25(1000, 0, 100) == pytest.approx(37.3 + 30 - 0.058, abs=0.01)


def test_lower_speed_and_fewer_trucks_are_quieter():
    assert noise.emission_lm25(800, 10, 30) < noise.emission_lm25(800, 10, 50)
    assert noise.emission_lm25(800, 5, 50) < noise.emission_lm25(800, 10, 50)
    # doubling the traffic adds 3 dB
    assert noise.emission_lm25(1600, 10, 50) - noise.emission_lm25(800, 10, 50) == pytest.approx(3.01, abs=0.01)


def test_speed_is_clamped_to_rls90_range():
    assert noise.emission_lm25(500, 10, 20) == pytest.approx(noise.emission_lm25(500, 10, 30))


def test_surface_correction():
    def d_stro(osm_surface, speed):
        return noise.surface_correction(noise.surface_class(osm_surface), speed)

    assert d_stro("asphalt", 50) == 0
    assert d_stro("sett", 50) == 6.0
    assert d_stro("sett", 30) == 3.0
    assert d_stro("paving_stones", 40) == 2.5
    assert d_stro(None, 50) == 0
    # vectorised: one class, three speeds
    assert noise.surface_correction(noise.surface_class("sett"), np.array([30, 40, 50])).tolist() == [3, 4.5, 6]


def test_distance_correction_line_source():
    assert noise.distance_correction(25) == pytest.approx(0)
    assert noise.distance_correction(50) == pytest.approx(-3.01, abs=0.01)


def test_leq_and_periods():
    assert noise.leq([60, 60, 60]) == pytest.approx(60)
    assert noise.leq([60, 50]) == pytest.approx(57.4, abs=0.05)
    per = noise.period_levels(np.full(24, 60.0))
    # constant level: Lden = L + 10 lg((12 + 4*10^0.5 + 8*10)/24) = L + 6.39
    assert per["Lden"] == pytest.approx(66.39, abs=0.01)
    assert per["L16"] == pytest.approx(60) and per["L8"] == pytest.approx(60)


def test_period_levels_vectorised():
    h = np.stack([np.full(24, 50.0), np.full(24, 70.0)])
    assert noise.period_levels(h)["Ld"] == pytest.approx([50, 70])


def test_finite_piece_reduces_to_infinite_line():
    g = noise.piece_gain(0.0, 20.0, -1e7, 0.0, 1e7, 0.0)
    assert g == pytest.approx(25 / 20, rel=1e-4)
    # a half-infinite line seen from its end gives half the energy
    g_half = noise.piece_gain(0.0, 20.0, 0.0, 0.0, 1e7, 0.0)
    assert g_half == pytest.approx(25 / 40, rel=1e-4)
    # splitting a piece in two keeps the total
    g1 = noise.piece_gain(5.0, 15.0, -50.0, 0.0, 10.0, 0.0)
    g2 = noise.piece_gain(5.0, 15.0, 10.0, 0.0, 80.0, 0.0)
    assert g1 + g2 == pytest.approx(noise.piece_gain(5.0, 15.0, -50.0, 0.0, 80.0, 0.0))


def test_barrier_attenuation():
    assert noise.barrier_attenuation(0.0) == 0
    assert noise.barrier_attenuation(-1.0) == 0
    small, large = noise.barrier_attenuation(0.1), noise.barrier_attenuation(1.0)
    assert 4.7 < small < large <= 20.0
    assert noise.barrier_attenuation(100.0) == 20.0


def test_path_difference_over_building():
    d = noise.path_difference(10.0, 12.0, 2.0, 12.0)
    assert d > 5
    # a 1 m wall far below the line of sight does not block
    assert noise.path_difference(10.0, 0.2, 10.0, 1.0, hs=0.5, hr=20.0) < 0

