"""Project-wide settings: paths, thresholds, time periods, noise limits, Monte Carlo defaults."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"  # raw downloads (cache, gitignored)
OUT = ROOT / "out"  # generated twin, report (gitignored)
DOCS = ROOT / "docs"
FIGURES = DOCS / "figures" / "generated"  # figures used by the report in docs/
TABLES = DOCS / "_generated"  # markdown tables included by the report in docs/

USER_AGENT = "enc-ms-project/0.2 (university course project; Brno traffic noise)"

# --- Network -------------------------------------------------------------------
MIN_AADT = 3000  # "important streets": at least 3,000 motor vehicles per day (car_25 >= 3)
SENSOR_SEGMENT_RADIUS_M = 60  # segments this close to a vehicle sensor are always included
HEAVY_SHARE_CAP_PCT = 60.0  # truck share above this is treated as a data error (capped, flagged)

# --- Time periods (hours are local time, h = start of the hour) -----------------
DAY = list(range(6, 18))  # Lden day period 06-18 (Czech strategic noise mapping)
EVENING = list(range(18, 22))  # 18-22
NIGHT = [22, 23, 0, 1, 2, 3, 4, 5]  # 22-06
LEGAL_DAY = list(range(6, 22))  # NV 272/2011: road traffic day = 06-22 (LAeq,16h); night = NIGHT (LAeq,8h)

# --- Noise limits ----------------------------------------------------------------
# Government Regulation No. 272/2011 Coll. (NV 272/2011 Sb.), Annex 3, as amended by 241/2018 Sb.:
# base 50 dB + correction for the protected outdoor space of buildings; night -10 dB.
#   +10 dB: roads permitted after 31 Dec 2000  -> 60 / 50 dB
#   +18 dB: roads permitted before 1 Jan 2001  -> 68 / 58 dB (nearly all streets in Brno)
# The road-traffic indicators are LAeq,16h (06-22) and LAeq,8h (22-06).
LIMITS = {
    "pre2001": {"label": "NV 272/2011, roads before 2001", "day": 68.0, "night": 58.0},
    "post2000": {"label": "NV 272/2011, roads after 2000", "day": 60.0, "night": 50.0},
}
PRIMARY_LIMIT = "pre2001"
# WHO Environmental Noise Guidelines (2018), road traffic: health-based recommendation.
WHO_LDEN = 53.0
WHO_LNIGHT = 45.0

# --- Receivers, buildings --------------------------------------------------------
RECEIVER_FALLBACK_M = 15.0  # distance used where no building faces the road
MIN_FACADE_M = 5.0  # a facade closer than this to the road axis is clamped (half road width)
RAY_STEP_M = 25.0  # spacing of the perpendicular rays used to find the first row of buildings
RAY_MAX_M = 60.0  # how far from the road axis a building still counts as "first row"
RAY_START_M = 3.0  # rays start this far from the axis (inside the carriageway)
DEFAULT_BUILDING_HEIGHT_M = 12.0  # about four storeys, typical for Brno when OSM has no height
SOURCE_HEIGHT_M = 0.5
RECEIVER_HEIGHT_M = 4.0  # as in strategic noise mapping
BARRIER_FREQ_HZ = 500.0  # representative frequency for A-weighted road noise
BARRIER_MAX_DB = 20.0  # cap of single-diffraction attenuation (ISO 9613-2)
QUIET_SIDE_LDEN = 55.0  # rear facade below this Lden = "quiet side" (indicator, not legal)

# --- Validation ------------------------------------------------------------------
VALIDATION_DISTANCES_M = (15.0, 30.0)
VALIDATION_RADIUS_M = 300.0  # segments within this distance contribute to a receiver

# --- Monte Carlo -----------------------------------------------------------------
MC_RUNS = 200
SEED = 2026
MC_AADT_SIGMA = 0.10  # multiplicative (log-normal) error of the published AADT besides rounding
MC_HEAVY_SIGMA = 0.20  # multiplicative error of the heavy-vehicle share
MC_SPEED_SIGMA = 0.10  # relative error of the effective speed
MC_NIGHT_SIGMA = 0.30  # log-normal error of the night traffic (not measured, RLS-90 reference share)
MC_DISTANCE_SPREAD = 0.20  # receiver distance varies uniformly by +-20 %
MC_MODEL_SIGMA_DB = 2.0  # error of the emission/propagation model itself (engineering methods: 2-3 dB)
P_LIKELY = 0.9
P_UNLIKELY = 0.1

# --- Projection ------------------------------------------------------------------
LAT0, LON0 = 49.195, 16.608  # Brno centre, origin of the local metric projection
