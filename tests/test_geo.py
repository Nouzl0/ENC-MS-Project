import numpy as np
import pytest
import shapely

from enc_ms_project import geo


def test_geodesic_length():
    # meridian arc 49-50 deg N on WGS 84 is 111,219 m
    assert geo.geodesic_length_m([[16.6, 49.0], [16.6, 50.0]]) == pytest.approx(111_219, rel=1e-4)


def test_projection_round_trip_and_scale():
    lon, lat = 16.65, 49.22
    x, y = geo.to_xy(lon, lat)
    lo, la = geo.to_lonlat(x, y)
    assert lo == pytest.approx(lon) and la == pytest.approx(lat)
    # local projection agrees with the geodesic distance within 0.2 %
    a, b = [16.55, 49.17], [16.70, 49.24]
    xy = geo.path_to_xy([a, b])
    assert np.hypot(*(xy[1] - xy[0])) == pytest.approx(geo.geodesic_length_m([a, b]), rel=2e-3)


def test_sample_along_spacing_and_tangent():
    pts, tan = geo.sample_along(np.array([[0, 0], [100, 0]]), 25)
    assert pts[:, 0] == pytest.approx([12.5, 37.5, 62.5, 87.5])
    assert tan == pytest.approx(np.tile([1.0, 0.0], (4, 1)))
    pts, _ = geo.sample_along(np.array([[0, 0], [10, 0]]), 25)
    assert len(pts) == 1 and pts[0, 0] == pytest.approx(5)


def test_point_at_fraction():
    p, t = geo.point_at_fraction(np.array([[0, 0], [10, 0], [10, 10]]), 0.75)
    assert p == pytest.approx([10, 5]) and t == pytest.approx([0, 1])


def test_perpendicular_ray_hits_building():
    pts, tan = geo.sample_along(np.array([[0, 0], [100, 0]]), 50)
    nrm = geo.normals(tan)  # left of an eastbound road = north
    rays = geo.rays(pts, nrm, 3, 60)
    house = shapely.box(0, 12, 40, 24)
    hits = shapely.intersects(rays, house)
    assert hits.tolist() == [True, False]
    inter = shapely.intersection(rays[0], house)
    d = shapely.distance(shapely.points(pts[0]), inter)
    assert d == pytest.approx(12)
    assert shapely.length(inter) == pytest.approx(12)
