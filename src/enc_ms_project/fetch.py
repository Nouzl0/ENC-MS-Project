"""Download every data source into data/ (only what is missing, unless refresh=True)."""
import numpy as np

from .sources import noisemap, osm, sensors, traffic


def segments_bbox(segs, margin=0.002):
    pts = np.array([p for s in segs for p in s.path])
    return (float(pts[:, 1].min() - margin), float(pts[:, 0].min() - margin),
            float(pts[:, 1].max() + margin), float(pts[:, 0].max() + margin))


def fetch_all(refresh=False, log=print):
    def need(path):
        return refresh or not path.exists()

    if need(sensors._zip_path("live")) or need(sensors._zip_path("history")):
        log("Downloading hourly traffic sensors (data.brno.cz) ...")
        sensors.fetch()
    series = sensors.load()
    if need(traffic.CACHE):
        log("Downloading road segments with yearly traffic (BKOM, ArcGIS) ...")
        traffic.fetch(sensors.vehicle_locations(series))
    segs = traffic.load()
    if need(noisemap.CACHE):
        log("Downloading the official 2022 noise map (gis.brno.cz, ~14 MB) ...")
        noisemap.fetch()
    bbox = segments_bbox(segs)
    if need(osm.ROADS):
        log("Downloading OpenStreetMap roads (Overpass) ...")
        osm.fetch_roads(bbox)
    if need(osm.BUILDINGS):
        log("Downloading OpenStreetMap buildings in 25 tiles (Overpass, a few minutes) ...")
        osm.fetch_buildings(bbox)
    log(f"Data ready: {len(segs)} segments, {len(series)} vehicle sensor series.")
