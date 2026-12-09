"""Figures (PNG) and markdown tables for the report in docs/, generated from a pipeline State."""
import json
import re
from collections import Counter

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402
from matplotlib.colors import BoundaryNorm, ListedColormap  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Patch, Rectangle  # noqa: E402

from . import noise, simulate, traffic  # noqa: E402
from .config import (FIGURES, LEGAL_DAY, LIMITS, NIGHT, QUIET_SIDE_LDEN, RAY_MAX_M, TABLES,  # noqa: E402
                     WHO_LDEN, WHO_LNIGHT)
from .sources import noisemap  # noqa: E402
from .twin import scenario_summary  # noqa: E402

# palette (dataviz reference instance, light mode)
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
S1, S2, S3 = "#257de0", "#f47230", "#00b894"
CRITICAL, NEUTRAL = "#dc3c3d", "#c9c9c9"
BOX_FILL, BOX_EDGE = "#84b9f3", "#1b64be"  # validation boxes (steps of the blue ramp)
# under / over the limit, for thin lines on white (passes the dataviz palette validator)
UNDER2, UNDER1, OVER1, OVER2 = "#1757ac", "#6aabf1", "#f07070", "#a82122"

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Segoe UI", "DejaVu Sans", "Arial"],
    "font.size": 9, "text.color": INK, "axes.labelcolor": INK2, "axes.edgecolor": AXIS,
    "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titlesize": 10, "axes.titleweight": "semibold",
    "legend.frameon": False, "figure.dpi": 150, "savefig.bbox": "tight", "lines.linewidth": 1.6,
    "lines.solid_capstyle": "round",
})


def _save(fig, name):
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / name, facecolor="white")
    plt.close(fig)


# ----------------------------------------------------------------------------- traffic
def _shade_unmeasured(ax, observed):
    for h in range(24):
        if h not in observed:
            ax.axvspan(h - 0.5, h + 0.5, color="#f1f1f1", lw=0, zorder=0)


def fig_profiles(st):
    tm = st.tm
    fig, (a, b) = plt.subplots(1, 2, figsize=(8.6, 3.1), sharey=True)
    hours = np.arange(24)
    cols = [S1, S2, S3]
    usable = [p for p in tm.series if p.usable]
    for ax in (a, b):
        _shade_unmeasured(ax, tm.observed_hours)
    for c, p in zip(cols, usable):
        a.plot(hours, 100 * p.annual_shape, color=c, label=p.name.replace(", vozidla", ""))
    a.plot(hours, 100 * tm.profile, color=INK, lw=2.2, label="used for all streets")
    a.set_title("Average day at the three sensors")
    for c, t, lab in zip(cols, traffic.DAY_TYPES, ("Working day", "Saturday", "Sunday / holiday")):
        b.plot(hours, 100 * tm.profiles[t] * tm.day_factor[t], color=c, label=f"{lab} (×{tm.day_factor[t]:.2f})")
    b.set_title("By day type (× traffic of the average day)")
    for ax in (a, b):
        ax.set_xticks(range(0, 24, 3))
        ax.set_xlabel("Hour of day")
        ax.set_xlim(-0.5, 23.5)
        ax.set_ylim(0, 9.2)
        ax.grid(axis="x", visible=False)
        ax.text(23.3, 9.0, "grey: dark,\nnot measured", fontsize=7, color=INK2, ha="right", va="top")
    a.legend(fontsize=7.5, loc="upper left", bbox_to_anchor=(0.0, -0.22), ncol=2)
    b.legend(fontsize=7.5, loc="upper left", bbox_to_anchor=(0.0, -0.22), ncol=2)
    a.set_ylabel("% of daily traffic")
    _save(fig, "traffic_profiles.png")


# ----------------------------------------------------------------------------- maps
def _base_map(ax):
    """An empty map axis: equal scale, no ticks, grid or frame."""
    ax.set_aspect("equal")
    ax.set_xticks([]), ax.set_yticks([])
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)


def _draw_segments(ax, st, values, cmap, norm):
    """Assessed segments coloured by value (highest drawn last), the others as thin grey lines."""
    lines = [s.xy for s in st.segs]
    ass = st.inp.assessed
    thin = [l_ for l_, a in zip(lines, ass) if not a]
    ax.add_collection(LineCollection(thin, colors=NEUTRAL, linewidths=0.5))
    idx = np.where(ass)[0]
    order = idx[np.argsort(values[idx])]
    lc = LineCollection([lines[i] for i in order], cmap=cmap, norm=norm, linewidths=1.3)
    lc.set_array(values[order])
    ax.add_collection(lc)
    allxy = np.vstack(lines)
    ax.set_xlim(allxy[:, 0].min() - 300, allxy[:, 0].max() + 300)
    ax.set_ylim(allxy[:, 1].min() - 300, allxy[:, 1].max() + 300)
    return lc


LABELLED_STREETS = ("Vídeňská", "Křenová", "Sokolova", "D1", "D2")


def _label_streets(ax, st, names=LABELLED_STREETS):
    """Write a few street names at the middle of their longest segment."""
    import matplotlib.patheffects as pe
    for name in names:
        segs = [s for s in st.segs if s.name == name]
        if not segs:
            continue
        xy = np.asarray(max(segs, key=lambda s: s.length_m).xy)
        x, y = xy[len(xy) // 2]
        ax.text(x, y, name, fontsize=7, color=INK, ha="center", va="center", zorder=5,
                path_effects=[pe.withStroke(linewidth=2.5, foreground="white")])


def fig_maps(st):
    base = st.results["baseline"]
    lim = LIMITS[st.limit]
    cmap = ListedColormap([UNDER2, UNDER1, OVER1, OVER2])
    norm = BoundaryNorm([-100, -5, 0, 5, 100], 4)
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 5.2))
    for ax, key, title, limit in zip(axes, ("L16", "L8"),
                                     (f"Day level (06–22), limit {lim['day']:.0f} dB",
                                      f"Night level (22–06), limit {lim['night']:.0f} dB"),
                                     (lim["day"], lim["night"])):
        _base_map(ax)
        _draw_segments(ax, st, base.periods[key] - limit, cmap, norm)
        _label_streets(ax, st)
        ax.set_title(title)
    labels = ["more than 5 dB under", "0–5 dB under", "0–5 dB over", "more than 5 dB over"]
    handles = [Patch(color=c, label=lab) for c, lab in zip([UNDER2, UNDER1, OVER1, OVER2], labels)]
    handles.append(Patch(color=NEUTRAL, label=f"no building within {RAY_MAX_M:.0f} m"))
    fig.legend(handles=handles, loc="lower center", ncol=5, fontsize=8,
               title="Level at the most exposed facade, compared with the limit", title_fontsize=8)
    fig.subplots_adjust(bottom=0.12, wspace=0.02)
    _save(fig, "map_levels.png")


def fig_prob_map(st):
    mc = st.results["baseline"].mc
    cls = mc["cls"]
    val = np.select([cls == "likely", cls == "possible"], [2, 1], 0).astype(float)
    cmap = ListedColormap([UNDER1, OVER1, OVER2])
    norm = BoundaryNorm([-0.5, 0.5, 1.5, 2.5], 3)
    fig, ax = plt.subplots(figsize=(6.4, 6.4))
    _base_map(ax)
    _draw_segments(ax, st, val, cmap, norm)
    _label_streets(ax, st)
    fig.legend(handles=[Patch(color=OVER2, label="likely over (90 % or more)"),
                        Patch(color=OVER1, label="possibly over (10–90 %)"),
                        Patch(color=UNDER1, label="unlikely over (below 10 %)"),
                        Patch(color=NEUTRAL, label=f"not assessed (no building within {RAY_MAX_M:.0f} m)")],
               loc="lower center", ncol=2, fontsize=8)
    fig.subplots_adjust(bottom=0.1)
    _save(fig, "map_exceedance_probability.png")


# ----------------------------------------------------------------------------- results
def fig_hours(st):
    base = st.results["baseline"]
    over = simulate.legal_hours_over(base.hourly, st.limit) & st.inp.assessed[:, None]
    n = over.sum(axis=0)
    fig, ax = plt.subplots(figsize=(7.4, 2.6))
    hours = np.arange(24)
    colors = [S1 if h in LEGAL_DAY else "#0f4a96" for h in hours]
    ax.bar(hours, n, width=0.62, color=colors)
    for h in (int(np.argmax(n)),):
        ax.text(h, n[h], f"{n[h]:,}", ha="center", va="bottom", fontsize=8)
    ax.set_xticks(range(0, 24, 2))
    ax.set_xlabel("Hour of day")
    ax.set_ylabel("Segments")
    ax.legend(handles=[Patch(color=S1, label=f"day hours (limit {LIMITS[st.limit]['day']:.0f} dB)"),
                       Patch(color="#0f4a96", label=f"night hours (limit {LIMITS[st.limit]['night']:.0f} dB)")],
              fontsize=8, loc="upper center", ncol=2)
    ax.set_ylim(0, n.max() * 1.25)
    ax.grid(axis="x", visible=False)
    _save(fig, "hours_over_limit.png")


def fig_scenarios(st):
    rows = scenario_summary(st)
    fig, (a, b) = plt.subplots(1, 2, figsize=(9.2, 3.0), sharey=True)
    y = np.arange(len(rows))[::-1]
    names = [SHORT_NAMES.get(r["name"], r["name"]) for r in rows]
    vals = np.array([r["over_any"] for r in rows])
    lo = np.array([r["mc_p05"] for r in rows])
    hi = np.array([r["mc_p95"] for r in rows])
    mean = np.array([r["mc_mean"] for r in rows])
    a.barh(y, vals, height=0.5, color=S1)
    a.errorbar(mean, y, xerr=[mean - lo, hi - mean], fmt="o", color=INK, ms=3.5, capsize=3, lw=1)
    for yy, v in zip(y, vals):
        a.text(v + vals.max() * 0.02, yy + 0.3, f"{v:,}", va="center", fontsize=8)
    a.set_yticks(y, names, fontsize=8.5)
    a.set_title("Segments over the limit")
    bvals = np.array([r["buildings_over"] for r in rows])
    b.barh(y, bvals, height=0.5, color=S1)
    for yy, v in zip(y, bvals):
        b.text(v + bvals.max() * 0.02, yy, f"{v:,}", va="center", fontsize=8)
    b.set_title("First-row buildings over the limit")
    for ax in (a, b):
        ax.grid(axis="y", visible=False)
    _save(fig, "scenarios.png")


# ----------------------------------------------------------------------------- validation
def fig_validation(st):
    v = st.val
    fig, axes = plt.subplots(1, 2, figsize=(8.8, 3.4), sharey=True)
    labels = ["<50"] + [f"{lo}-{hi}" for lo, hi in _bands()]
    for ax, est, title in zip(axes, (v.lden_free, v.lden_shielded), ("Without buildings", "With buildings")):
        data, pos = [], []
        for k, b in enumerate(range(-1, len(labels) - 1)):
            sel = v.band == b
            if sel.sum() >= 5:
                data.append(est[sel])
                pos.append(k)
        ax.boxplot(data, positions=pos, widths=0.5, patch_artist=True, showfliers=False, whis=(5, 95),
                        medianprops={"color": INK, "lw": 1.5}, whiskerprops={"color": INK2},
                        capprops={"color": INK2}, boxprops={"facecolor": BOX_FILL, "edgecolor": BOX_EDGE})
        for k in range(len(labels)):
            lo = 45 if k == 0 else 50 + 5 * (k - 1)
            ax.add_patch(Rectangle((k - 0.4, lo), 0.8, 5, facecolor="none", edgecolor=CRITICAL, lw=1.2))
        ax.set_xticks(range(len(labels)), labels, fontsize=8)
        ax.set_xlabel("Official noise map 2022, Lden band (dB)")
        bias = st.val.metrics["free" if title.startswith("Without") else "shielded"]["bias_db"]
        ax.set_title(f"{title}: model {bias:.1f} dB louder on average", fontsize=9)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("Modelled Lden (dB)")
    axes[1].legend(handles=[Patch(facecolor="none", edgecolor=CRITICAL, label="official band"),
                            Patch(facecolor=BOX_FILL, edgecolor=BOX_EDGE, label="model: middle half of points")],
                   fontsize=8, loc="upper left")
    _save(fig, "validation_bands.png")


def _bands():
    """(low, high) dB of the official noise map bands, read from the cached download."""
    data = json.loads(noisemap.CACHE.read_text(encoding="utf-8"))
    return sorted((f["attributes"]["db_low"], f["attributes"]["db_high"]) for f in data)


def fig_shielding_example():
    """Cross-section: level against distance, free field vs. behind a building."""
    d = np.linspace(6, 120, 300)
    l25 = float(noise.emission_lm25(1000, 8, 50))
    free = l25 + noise.distance_correction(d)
    near, depth, h = 15.0, 12.0, 15.0
    behind = d > near + depth
    shielded = free.copy()
    a, b = near, d[behind] - near - depth
    shielded[behind] -= noise.barrier_attenuation(noise.path_difference(a, depth, b, h))
    inside = (d >= near) & (d <= near + depth)
    shielded[inside] = np.nan
    fig, ax = plt.subplots(figsize=(6.6, 2.8))
    ax.add_patch(Rectangle((near, 30), depth, 50, color=GRID))
    ax.text(near + depth / 2, 76, f"building\n{h:.0f} m high", ha="center", va="top", fontsize=8, color=INK2)
    ax.plot(d, free, color=S1, label="without the building")
    ax.plot(d, shielded, color=S2, label="with the building")
    ax.set_ylim(35, 80), ax.set_xlim(0, 120)
    ax.set_xlabel("Distance from the road axis (m)")
    ax.set_ylabel("Noise level (dB)")
    ax.set_title("1,000 vehicles per hour, 8 % trucks, 50 km/h")
    ax.legend(fontsize=8, loc="upper right")
    _save(fig, "shielding_example.png")


# ----------------------------------------------------------------------------- diagrams
def _box(ax, x, y, w, h, title, body="", fill="#ffffff", edge=AXIS, title_size=8.5):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0,rounding_size=0.12",
                                facecolor=fill, edgecolor=edge, lw=1.0))
    if body:
        ax.text(x, y + h / 2 - 0.14, title, ha="center", va="top", fontsize=title_size, weight="semibold", color=INK)
        ax.text(x, y + h / 2 - 0.44, body, ha="center", va="top", fontsize=6.8, color=INK2, linespacing=1.35)
    else:
        ax.text(x, y, title, ha="center", va="center", fontsize=title_size, weight="semibold", color=INK)


def _arrow(ax, a, b, label="", rad=0.0, label_pos=0.5, offset=(0, 0.12)):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=11, color=INK2, lw=1.1,
                                 connectionstyle=f"arc3,rad={rad}", shrinkA=2, shrinkB=2))
    if label:
        x = a[0] + (b[0] - a[0]) * label_pos + offset[0]
        y = a[1] + (b[1] - a[1]) * label_pos + offset[1]
        ax.text(x, y, label, ha="center", va="center", fontsize=7.2, color=INK2, style="italic",
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.0})


def _canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, w * 2), ax.set_ylim(0, h * 2)
    ax.axis("off")
    return fig, ax


def fig_pipeline():
    """Data flow of the project (inputs -> models -> outputs)."""
    fig, ax = _canvas(8.4, 3.7)
    inp, out = "#eef5fd", "#f6f6f6"
    W, H = 4.3, 1.2
    xs = (2.35, 8.4, 14.45)
    r, l_ = W / 2, -W / 2
    _box(ax, xs[0], 6.3, W, H, "Annual traffic per street", "city road company,\n3,084 segments", inp)
    _box(ax, xs[0], 4.75, W, H, "Hourly traffic sensors", "city cameras", inp)
    _box(ax, xs[0], 3.2, W, H, "OpenStreetMap", "names, speed limits,\nsurfaces, 105k buildings", inp)
    _box(ax, xs[0], 1.2, W, H, "Official noise map 2022", "Lden in 5 dB bands", inp)
    _box(ax, xs[1], 5.5, W, H, "Traffic model", "vehicles and trucks\nin every hour")
    _box(ax, xs[1], 3.75, W, H, "Noise model", "RLS-90, first-row facades,\nshielding by buildings")
    _box(ax, xs[1], 2.0, W, H, "Simulation", "current state + 5 measures,\nMonte Carlo 200 runs")
    _box(ax, xs[2], 6.0, W, H, "Digital twin", "DTDL models, twin graph,\nAzure Digital Twins import", out)
    _box(ax, xs[2], 4.35, W, H, "Twin view", "interactive map,\nwhat-if controls", out)
    _box(ax, xs[2], 2.7, W, H, "Results", "where, when, how certain,\nwhich measures", out)
    _box(ax, xs[2], 1.0, W, 0.9, "Validation", "", out)
    _arrow(ax, (xs[0] + r, 6.3), (xs[1] + l_, 5.7))
    _arrow(ax, (xs[0] + r, 4.75), (xs[1] + l_, 5.3))
    _arrow(ax, (xs[0] + r, 3.2), (xs[1] + l_, 3.65))
    _arrow(ax, (xs[1], 5.5 - H / 2), (xs[1], 3.75 + H / 2))
    _arrow(ax, (xs[1], 3.75 - H / 2), (xs[1], 2.0 + H / 2))
    for y in (6.0, 4.35, 2.7):
        _arrow(ax, (xs[1] + r, 2.1), (xs[2] + l_, y))
    _arrow(ax, (xs[1] + r, 1.8), (xs[2] + l_, 1.1))
    _arrow(ax, (xs[0] + r, 1.0), (xs[2] + l_, 0.85))
    _save(fig, "pipeline.png")


def fig_dtdl():
    """DTDL interfaces and relationships of the twin."""
    fig, ax = _canvas(8.6, 4.6)
    W, H = 5.0, 1.25
    cx, lx, rx = 8.6, 2.75, 14.45
    _box(ax, cx, 8.3, W, H, "City", "segmentsOverLimit, buildingsOverLimit,\nlimitDayDb, limitNightDb, dataDate")
    _box(ax, rx, 8.3, W, H, "Scenario", "speedCapKmh, nightSpeedCapKmh,\nheavyFactor, segmentsOverLimit, ...")
    _box(ax, lx, 5.7, W, H, "Street", "name, roadClass, maxL16Db, maxL8Db,\nsegmentsOverLimit, maxProbExceed")
    _box(ax, rx, 5.7, W, H, "TrafficSensor", "sensorIds, validDays, meanDailyVehicles,\ntelemetry vehicleCount")
    _box(ax, cx, 3.2, W + 0.6, 1.85, "RoadSegment",
         "aadt, heavySharePct, speedLimitKmh, surface,\nreceiverDistanceM, hourlyVehicles (Map),\n"
         "hourlyNoiseDb (Map), noiseL16Db, noiseL8Db,\nprobExceed, officialLdenBand, telemetry noiseLevel")
    _box(ax, cx, 0.75, W, 1.1, "Building", "frontL16Db, frontL8Db, rearLdenDb,\nhasQuietSide, exceedsLimit")
    _arrow(ax, (cx - W / 2 + 0.4, 8.3 - H / 2), (lx + 0.8, 5.7 + H / 2), "hasStreet")
    _arrow(ax, (cx, 8.3 - H / 2), (cx, 3.2 + 0.93), "hasSegment (unnamed)", label_pos=0.55, offset=(0, 0))
    _arrow(ax, (cx + W / 2 - 0.4, 8.3 - H / 2), (rx - 0.8, 5.7 + H / 2), "hasSensor")
    _arrow(ax, (cx + W / 2, 8.3), (rx - W / 2, 8.3), "hasScenario", offset=(0, 0.6))
    _arrow(ax, (lx, 5.7 - H / 2), (cx - (W + 0.6) / 2, 3.4), "hasSegment", label_pos=0.45, offset=(-0.5, 0.1))
    _arrow(ax, (rx, 5.7 - H / 2), (cx + (W + 0.6) / 2, 3.4), "observes", label_pos=0.45, offset=(0.5, 0.1))
    _arrow(ax, (cx, 3.2 - 0.93), (cx, 0.75 + 0.55), "exposes", offset=(0.65, 0))
    _save(fig, "dtdl_models.png")


# ----------------------------------------------------------------------------- tables
def _md_table(header, rows, align=None):
    align = align or ["l"] + ["r"] * (len(header) - 1)
    sep = ["---:" if a == "r" else ":---" for a in align]
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join(sep) + " |"]
    # "24. dubna" would start a numbered list in Markdown and Typst: use a no-break space after the dot
    lines += ["| " + " | ".join(re.sub(r"^(\d+)\. ", "\\1.\u00a0", str(c)) for c in r) + " |" for r in rows]
    return "\n".join(lines) + "\n"


CAPTIONS = {
    "measure_here.md": ("tbl-measure", "Where to measure: uncertain segments (probability 10–90 %) with the most "
                        "first-row buildings. Probabilities are rounded down."),
    "results_summary.md": ("tbl-results", "Key results for the current state (limits 68 / 58 dB)."),
}


SHORT_NAMES = {
    "30 km/h on 50 km/h streets": "30 km/h",
    "Half of trucks and buses diverted": "Fewer trucks",
    "Noise-reducing surface": "Quiet surface",
    "30 km/h at night + half of trucks diverted": "Combined",
}


def _write(name, text):
    TABLES.mkdir(parents=True, exist_ok=True)
    if name in CAPTIONS:
        label, caption = CAPTIONS[name]
        text = f":::{{table}} {caption}\n:label: {label}\n\n{text}:::\n"
    (TABLES / name).write_text(text, encoding="utf-8")


def numbers(st):
    """Key numbers of the run (also written to docs/_generated/numbers.json)."""
    segs, base, inp = st.segs, st.results["baseline"], st.inp
    mc = base.mc
    sp = Counter(s.speed_source for s in segs)
    over_h = simulate.legal_hours_over(base.hourly, st.limit) & inp.assessed[:, None]
    br = st.bres
    rear_ok = ~np.isnan(br.rear["Lden"])
    alt = simulate.with_limit({"baseline": base}, inp, "post2000")["baseline"]
    return {
        "data_date": st.data_date,
        "segments": len(segs), "length_km": round(sum(s.length_m for s in segs) / 1000, 1),
        "streets": len(st.streets), "osm_matched": sum(1 for s in segs if s.speed_source != "default"),
        "named": sum(1 for s in segs if s.name), "speed_osm": sp["osm"], "speed_class_default": sp["osm-default"],
        "speed_default": sp["default"], "tunnel": int(inp.tunnel.sum()),
        "heavy_flagged": sum(1 for s in segs if s.heavy_flag),
        "near_sensor_only": sum(1 for s in segs if s.near_sensor_only),
        "assessed": int(inp.assessed.sum()), "not_fronting": int((~inp.assessed & ~inp.tunnel).sum()),
        "receiver_median": round(float(np.median(inp.receiver[inp.assessed])), 1),
        "buildings": len(st.bld), "buildings_height_known": int(st.bld.height_known.sum()),
        "first_row": len(br.index), "rays": st.front_row.n_rays, "ray_hits": st.front_row.n_hits,
        "over_day": int(base.over_day.sum()), "over_night": int(base.over_night.sum()),
        "over_any": int(base.over_any.sum()), "over_both": int((base.over_day & base.over_night).sum()),
        "over_any_post2000": int(alt.over_any.sum()),
        "over_day_post2000": int(alt.over_day.sum()), "over_night_post2000": int(alt.over_night.sum()),
        "mc_runs": st.runs,
        "mc_mean": round(float(mc["count_any"].mean()), 1), "mc_p05": float(np.percentile(mc["count_any"], 5)),
        "mc_p95": float(np.percentile(mc["count_any"], 95)),
        "likely": int(((mc["cls"] == "likely") & inp.assessed).sum()),
        "possible": int(((mc["cls"] == "possible") & inp.assessed).sum()),
        "unlikely": int(((mc["cls"] == "unlikely") & inp.assessed).sum()),
        "buildings_over": int(br.over["baseline"].sum()),
        "rear_evaluated": int(rear_ok.sum()),
        "quiet_side": int((br.rear["Lden"][rear_ok] < QUIET_SIDE_LDEN).sum()),
        "quiet_side_of_over": int(((br.rear["Lden"] < QUIET_SIDE_LDEN) & br.over["baseline"] & rear_ok).sum()),
        "rear_shield_median": round(float(np.median(br.rear_shield_db)), 1),
        "hours_peak": int(np.argmax(over_h.sum(axis=0))), "hours_peak_count": int(over_h.sum(axis=0).max()),
        "night_hours_over_mean": (round(float(over_h[:, NIGHT].sum(axis=1)[base.over_night].mean()), 1)
                                  if base.over_night.any() else 0),
        "mean_lden_assessed": round(float(base.periods["Lden"][inp.assessed].mean()), 1),
        "who_lden_over": int((base.periods["Lden"] > WHO_LDEN)[inp.assessed].sum()),
        "who_lnight_over": int((base.periods["Ln"] > WHO_LNIGHT)[inp.assessed].sum()),
        "validation": st.val.metrics,
        "day_factor": {k: round(v, 3) for k, v in st.tm.day_factor.items()},
        "calendar": {k: round(v, 3) for k, v in st.tm.weights.items()},
        "night_share_pct": round(float(100 * st.tm.profile[NIGHT].sum()), 1),
        "evening_share_pct": round(float(100 * st.tm.profile[18:22].sum()), 1),
    }


def _measure_here(st, k=8):
    """Rows of the "where to measure" table: possible segments with the most first-row buildings."""
    base = st.results["baseline"]
    mc = base.mc
    nb = Counter(st.bres.seg.tolist())
    cand = [i for i in range(len(st.segs)) if st.inp.assessed[i] and mc["cls"][i] == "possible"]
    cand.sort(key=lambda i: (-nb.get(i, 0), abs(mc["p_any"][i] - 0.5)))
    seen, rows = set(), []
    for i in cand:
        s = st.segs[i]
        key = s.name or s.id
        if key in seen:
            continue
        seen.add(key)
        # round down, so that no "possible" segment is shown as 90 % (the threshold of "likely")
        pct = int(np.floor(100 * mc["p_any"][i]))
        rows.append([s.name or "unnamed", f"{base.periods['L8'][i]:.1f}", f"{pct}\u00a0%", nb.get(i, 0)])
        if len(rows) == k:
            break
    return rows


def tables(st):
    """Write numbers.json and the two tables included by the report."""
    n = numbers(st)
    _write("numbers.json", json.dumps(n, indent=2, ensure_ascii=False))
    _write("measure_here.md", _md_table(["Street", "Night level (dB)", "Probability over", "First-row buildings"],
                                        _measure_here(st)))
    lim = LIMITS[st.limit]
    rows = [
        ["Assessed segments (a home within 60 m)", f"{n['assessed']:,}"],
        [f"Over the day limit ({lim['day']:.0f} dB)", f"{n['over_day']:,}"],
        [f"Over the night limit ({lim['night']:.0f} dB)", f"{n['over_night']:,}"],
        ["Monte Carlo: likely / possibly / unlikely over", f"{n['likely']} / {n['possible']:,} / {n['unlikely']}"],
        ["First-row buildings over the limit", f"{n['buildings_over']:,}"],
        ["... of them with a quiet rear side", f"{n['quiet_side_of_over']:,}"],
    ]
    _write("results_summary.md", _md_table(["Current state", "Count"], rows, ["l", "r"]))
    return n


def write_all(st, log=print):
    """All figures and tables used by the report in docs/."""
    fig_profiles(st)
    fig_maps(st)
    fig_prob_map(st)
    fig_hours(st)
    fig_scenarios(st)
    fig_validation(st)
    fig_shielding_example()
    fig_pipeline()
    fig_dtdl()
    n = tables(st)
    log(f"Docs figures in {FIGURES.relative_to(FIGURES.parents[2])}, "
        f"tables in {TABLES.relative_to(TABLES.parents[1])}.")
    return n
