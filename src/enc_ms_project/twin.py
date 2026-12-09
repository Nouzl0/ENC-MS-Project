"""Digital twin: DTDL models, twin graph and Azure Digital Twins import files.

DTDL version 2 is used on purpose: Azure Digital Twins accepts v2 and v3, but
Azure Digital Twins Explorer imports only v2 models. The 24 hourly levels are
therefore a Map (hour -> dB) instead of a v3 Array.

Outputs (out/adt/):
* models/*.json          - one interface per file (az dt model create --from-directory)
* explorer_import.json   - graph import file of Azure Digital Twins Explorer
* bulk_import.ndjson     - Import Jobs API file (Header, Models, Twins, Relationships)
"""
import json
import math
import re

import numpy as np

from . import simulate
from .config import LIMITS, OUT, QUIET_SIDE_LDEN
from .geo import to_lonlat
from .streets import street_key

NS = "dtmi:encms:brno"
CITY, STREET, SEGMENT = f"{NS}:City;1", f"{NS}:Street;1", f"{NS}:RoadSegment;1"
SENSOR, BUILDING, SCENARIO = f"{NS}:TrafficSensor;1", f"{NS}:Building;1", f"{NS}:Scenario;1"
CONTEXT = "dtmi:dtdl:context;2"
HOURLY_MAP = {"@type": "Map", "mapKey": {"name": "hour", "schema": "string"},
              "mapValue": {"name": "value", "schema": "double"}}


def _p(name, schema, desc=None, unit=None):
    d = {"@type": "Property", "name": name, "schema": schema}
    if desc:
        d["description"] = desc
    if unit:
        d["comment"] = f"unit: {unit}"
    return d


def _rel(name, target, desc):
    return {"@type": "Relationship", "name": name, "target": target, "description": desc}


def _iface(dtmi, display, desc, contents):
    return {"@id": dtmi, "@type": "Interface", "@context": CONTEXT, "displayName": display,
            "description": desc, "contents": contents}


MODELS = [
    _iface(CITY, "City", "The city whose important streets are modelled.", [
        _p("name", "string"),
        _p("segmentCount", "integer"), _p("streetCount", "integer"),
        _p("segmentsOverLimit", "integer", "Segments whose facade level exceeds the day or night limit."),
        _p("buildingsOverLimit", "integer", "First-row buildings above the limit."),
        _p("limitDayDb", "double", "LAeq,16h limit used (06-22)."),
        _p("limitNightDb", "double", "LAeq,8h limit used (22-06)."),
        _p("limitName", "string"),
        _p("dataDate", "string", "Date the open data were downloaded."),
        _rel("hasStreet", STREET, "Named streets."),
        _rel("hasSegment", SEGMENT, "Segments without a street name."),
        _rel("hasSensor", SENSOR, "Hourly traffic sensors."),
        _rel("hasScenario", SCENARIO, "Evaluated measures."),
    ]),
    _iface(STREET, "Street", "A named street: the road segments sharing an OpenStreetMap name or number.", [
        _p("name", "string"), _p("roadClass", "string", "OpenStreetMap highway class."),
        _p("lengthM", "double"), _p("segmentCount", "integer"),
        _p("maxLdenDb", "double"), _p("maxL16Db", "double"), _p("maxL8Db", "double"),
        _p("segmentsOverLimit", "integer"), _p("maxProbExceed", "double"),
        _rel("hasSegment", SEGMENT, "Segments of the street."),
    ]),
    _iface(SEGMENT, "Road segment", "A BKOM traffic segment with its traffic inputs and simulated noise.", [
        _p("bkomObjectId", "integer"), _p("streetName", "string"), _p("roadClass", "string"),
        _p("geometry", "string", "GeoJSON LineString (WGS 84)."),
        _p("latitude", "double"), _p("longitude", "double"), _p("lengthM", "double"),
        _p("aadt", "double", "Annual average daily traffic 2025, vehicles per day."),
        _p("heavySharePct", "double", "Trucks and buses, % of AADT."),
        _p("speedLimitKmh", "double"), _p("speedSource", "string"), _p("surface", "string"),
        _p("inTunnel", "boolean"),
        _p("hasFacade", "boolean", "A building faces the segment within 60 m."),
        _p("receiverDistanceM", "double", "Distance of the assessed facade from the road axis."),
        _p("hourlyVehicles", HOURLY_MAP, "Vehicles per hour on an average day."),
        _p("hourlyNoiseDb", HOURLY_MAP, "LAeq,1h at the facade on an average day."),
        _p("noiseLdDb", "double"), _p("noiseLeDb", "double"), _p("noiseLnDb", "double"),
        _p("noiseLdenDb", "double"), _p("noiseL16Db", "double"), _p("noiseL8Db", "double"),
        _p("noiseLdenP05Db", "double"), _p("noiseLdenP95Db", "double"),
        _p("hoursOverLimit", "integer", "Hours whose LAeq,1h is above the limit of the period."),
        _p("exceedsDayLimit", "boolean"), _p("exceedsNightLimit", "boolean"),
        _p("probExceedDay", "double"), _p("probExceedNight", "double"), _p("probExceed", "double"),
        _p("exceedanceClass", "string", "likely / possible / unlikely (Monte Carlo)."),
        _p("officialLdenBand", "string", "Band of the official 2022 noise map at the receiver."),
        {"@type": "Telemetry", "name": "noiseLevel", "schema": "double"},
        {"@type": "Telemetry", "name": "trafficFlow", "schema": "double"},
        _rel("exposes", BUILDING, "First-row buildings whose dominant noise source is this segment."),
    ]),
    _iface(SENSOR, "Traffic sensor", "An hourly vehicle counter of the city (TSB).", [
        _p("name", "string"), _p("sensorIds", "string"), _p("latitude", "double"), _p("longitude", "double"),
        _p("vehicleClasses", "string"), _p("validDays", "integer", "Days with all reference hours 09-15, no outage."),
        _p("meanDailyVehicles", "double"), _p("usedForProfile", "boolean"),
        _p("segmentDistanceM", "double"), _p("shareOfSegmentAadt", "double"),
        {"@type": "Telemetry", "name": "vehicleCount", "schema": "double"},
        _rel("observes", SEGMENT, "Nearest modelled segment."),
    ]),
    _iface(BUILDING, "Building", "A first-row building along a modelled street (OpenStreetMap footprint).", [
        _p("osmId", "string"), _p("buildingType", "string"), _p("heightM", "double"),
        _p("heightKnown", "boolean"), _p("latitude", "double"), _p("longitude", "double"),
        _p("facadeDistanceM", "double"),
        _p("frontLdenDb", "double"), _p("frontL16Db", "double"), _p("frontL8Db", "double"),
        _p("rearLdenDb", "double"), _p("rearShieldingDb", "double"),
        _p("hasQuietSide", "boolean", f"Rear facade Lden below {QUIET_SIDE_LDEN:.0f} dB."),
        _p("exceedsLimit", "boolean"),
    ]),
    _iface(SCENARIO, "Scenario", "A measure evaluated by the simulation.", [
        _p("name", "string"), _p("description", "string"),
        _p("speedCapKmh", "double"), _p("nightSpeedCapKmh", "double"),
        _p("heavyFactor", "double"), _p("surfaceCorrectionDb", "double"),
        _p("segmentsOverDayLimit", "integer"), _p("segmentsOverNightLimit", "integer"),
        _p("segmentsOverLimit", "integer"), _p("expectedSegmentsOverLimit", "double"),
        _p("segmentsOverLimitP05", "double"), _p("segmentsOverLimitP95", "double"),
        _p("buildingsOverLimit", "integer"), _p("meanLdenChangeDb", "double"),
    ]),
]


def _r(x, nd=1):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), nd)


def _clean(d):
    return {k: v for k, v in d.items() if v is not None and v != ""}


def _hour_map(values, nd=1):
    return {f"{h:02d}": round(float(v), nd) for h, v in enumerate(values)}


def scenario_summary(st):
    base = st.results["baseline"]
    rows = []
    for k, r in st.results.items():
        sc = r.scenario
        mc = r.mc
        assessed = st.inp.assessed
        rows.append({
            "key": k, "name": sc.name, "description": sc.description, "scenario": sc,
            "over_day": int(r.over_day.sum()), "over_night": int(r.over_night.sum()),
            "over_any": int(r.over_any.sum()),
            "mc_mean": float(mc["count_any"].mean()) if mc else None,
            "mc_p05": float(np.percentile(mc["count_any"], 5)) if mc else None,
            "mc_p95": float(np.percentile(mc["count_any"], 95)) if mc else None,
            "buildings_over": int(st.bres.over[k].sum()),
            "d_lden": float(np.mean((r.periods["Lden"] - base.periods["Lden"])[assessed])),
        })
    return rows


def build_graph(st):
    segs, base = st.segs, st.results["baseline"]
    lim = LIMITS[st.limit]
    twins, rels = [], []

    def rel(src, name, tgt):
        rels.append({"$sourceId": src, "$relationshipId": f"{src}-{name}-{tgt}",
                     "$targetId": tgt, "$relationshipName": name})

    summary = scenario_summary(st)
    twins.append(_clean({
        "$dtId": "brno", "$metadata": {"$model": CITY}, "name": "Brno",
        "segmentCount": len(segs), "streetCount": len(st.streets),
        "segmentsOverLimit": int(base.over_any.sum()),
        "buildingsOverLimit": int(st.bres.over["baseline"].sum()),
        "limitDayDb": lim["day"], "limitNightDb": lim["night"], "limitName": lim["label"],
        "dataDate": st.data_date,
    }))

    hours_over = simulate.legal_hours_over(base.hourly, st.limit)
    vph = st.inp.aadt[:, None] * st.tm.profile[None, :]
    mc = base.mc
    for i, s in enumerate(segs):
        lon, lat = s.centroid
        per = {k: v[i] for k, v in base.periods.items()}
        twins.append(_clean({
            "$dtId": s.id, "$metadata": {"$model": SEGMENT},
            "bkomObjectId": s.objectid, "streetName": s.name, "roadClass": s.highway,
            "geometry": json.dumps({"type": "LineString",
                                    "coordinates": [[round(x, 6), round(y, 6)] for x, y in s.path]}),
            "latitude": round(lat, 6), "longitude": round(lon, 6), "lengthM": _r(s.length_m),
            "aadt": s.aadt, "heavySharePct": s.heavy_pct, "speedLimitKmh": s.speed_kmh,
            "speedSource": s.speed_source, "surface": s.surface, "inTunnel": bool(s.tunnel),
            "hasFacade": bool(s.fronting), "receiverDistanceM": _r(s.receiver_m),
            "hourlyVehicles": _hour_map(vph[i], 0), "hourlyNoiseDb": _hour_map(base.hourly[i]),
            "noiseLdDb": _r(per["Ld"]), "noiseLeDb": _r(per["Le"]), "noiseLnDb": _r(per["Ln"]),
            "noiseLdenDb": _r(per["Lden"]), "noiseL16Db": _r(per["L16"]), "noiseL8Db": _r(per["L8"]),
            "noiseLdenP05Db": _r(mc["period_p05"]["Lden"][i]) if mc else None,
            "noiseLdenP95Db": _r(mc["period_p95"]["Lden"][i]) if mc else None,
            "hoursOverLimit": int(hours_over[i].sum()) if st.inp.assessed[i] else 0,
            "exceedsDayLimit": bool(base.over_day[i]), "exceedsNightLimit": bool(base.over_night[i]),
            "probExceedDay": _r(mc["p_day"][i], 3) if mc else None,
            "probExceedNight": _r(mc["p_night"][i], 3) if mc else None,
            "probExceed": _r(mc["p_any"][i], 3) if mc else None,
            "exceedanceClass": str(mc["cls"][i]) if mc else None,
            "officialLdenBand": st.seg_band[i],
        }))
        if not s.name:
            rel("brno", "hasSegment", s.id)

    used_ids = set()
    for name, idx in sorted(st.streets.items()):
        sid = base_id = street_key(name)
        k = 2
        while sid in used_ids:  # e.g. "náměstí 28. října" and "náměstí 28.října" in OSM
            sid, k = f"{base_id}-{k}", k + 1
        used_ids.add(sid)
        sub = np.array(idx)
        twins.append(_clean({
            "$dtId": sid, "$metadata": {"$model": STREET}, "name": name,
            "roadClass": segs[idx[0]].highway,
            "lengthM": _r(sum(segs[i].length_m for i in idx)), "segmentCount": len(idx),
            "maxLdenDb": _r(base.periods["Lden"][sub].max()), "maxL16Db": _r(base.periods["L16"][sub].max()),
            "maxL8Db": _r(base.periods["L8"][sub].max()),
            "segmentsOverLimit": int(base.over_any[sub].sum()),
            "maxProbExceed": _r(mc["p_any"][sub].max(), 3) if mc else None,
        }))
        rel("brno", "hasStreet", sid)
        for i in idx:
            rel(sid, "hasSegment", segs[i].id)

    for p in st.tm.series:
        tid = "sensor-" + re.sub(r"[^a-z0-9]+", "-", p.key.lower()).strip("-")
        m = st.sensor_match.get(p.key)
        dt = st.tm.daytime.get(p.key, {})
        mean_daily = p.annual_total if p.usable else float(np.nansum(dt.get("mean", np.zeros(24))))
        twins.append(_clean({
            "$dtId": tid, "$metadata": {"$model": SENSOR}, "name": p.name,
            "sensorIds": p.key.split("/", 1)[1],
            "latitude": _r(p.lat, 6) if p.lat else None, "longitude": _r(p.lon, 6) if p.lon else None,
            "vehicleClasses": "classified (cars, vans, trucks, buses)" if p.has_heavy else "single count",
            "validDays": int(sum(p.n_days.values())), "meanDailyVehicles": _r(mean_daily, 0),
            "usedForProfile": bool(p.usable),
            "segmentDistanceM": _r(m[1]) if m else None,
            "shareOfSegmentAadt": _r(mean_daily / m[0].aadt, 2) if m and p.usable else None,
        }))
        rel("brno", "hasSensor", tid)
        if m:
            rel(tid, "observes", m[0].id)

    br = st.bres
    quiet = br.rear["Lden"] < QUIET_SIDE_LDEN
    for j, b in enumerate(br.index):
        poly = st.bld.polys[b]
        c = poly.centroid
        lon, lat = to_lonlat(c.x, c.y)
        bid = f"bld-{st.bld.ids[b]}"
        twins.append(_clean({
            "$dtId": bid, "$metadata": {"$model": BUILDING}, "osmId": st.bld.ids[b],
            "buildingType": st.bld.kinds[b], "heightM": _r(st.bld.heights[b]),
            "heightKnown": bool(st.bld.height_known[b]),
            "latitude": _r(lat, 6), "longitude": _r(lon, 6), "facadeDistanceM": _r(br.facade_m[j]),
            "frontLdenDb": _r(br.front["baseline"]["Lden"][j]), "frontL16Db": _r(br.front["baseline"]["L16"][j]),
            "frontL8Db": _r(br.front["baseline"]["L8"][j]),
            "rearLdenDb": _r(br.rear["Lden"][j]), "rearShieldingDb": _r(br.rear_shield_db[j]),
            "hasQuietSide": None if np.isnan(br.rear["Lden"][j]) else bool(quiet[j]),
            "exceedsLimit": bool(br.over["baseline"][j]),
        }))
        rel(segs[br.seg[j]].id, "exposes", bid)

    for row in summary:
        sc = row["scenario"]
        tid = f"scenario-{row['key']}"
        twins.append(_clean({
            "$dtId": tid, "$metadata": {"$model": SCENARIO}, "name": sc.name, "description": sc.description,
            "speedCapKmh": sc.speed_cap, "nightSpeedCapKmh": sc.night_speed_cap,
            "heavyFactor": sc.heavy_factor, "surfaceCorrectionDb": sc.surface_db,
            "segmentsOverDayLimit": row["over_day"], "segmentsOverNightLimit": row["over_night"],
            "segmentsOverLimit": row["over_any"],
            "expectedSegmentsOverLimit": _r(row["mc_mean"]), "segmentsOverLimitP05": _r(row["mc_p05"]),
            "segmentsOverLimitP95": _r(row["mc_p95"]), "buildingsOverLimit": row["buildings_over"],
            "meanLdenChangeDb": _r(row["d_lden"], 2),
        }))
        rel("brno", "hasScenario", tid)
    return twins, rels


def check_graph(models, twins, rels):
    """List of problems (empty = consistent): models, property names, relationship targets."""
    errs = []
    by_id = {m["@id"]: m for m in models}
    segment = r"[A-Za-z](?:[A-Za-z0-9_]*[A-Za-z0-9])?"  # DTMI path segment (DTDL v2 spec)
    dtmi = re.compile(rf"^dtmi:{segment}(?::{segment})*;[1-9][0-9]{{0,8}}$")
    for m in models:
        if not dtmi.match(m["@id"]):
            errs.append(f"bad DTMI {m['@id']}")
        names = [c["name"] for c in m["contents"]]
        if len(names) != len(set(names)):
            errs.append(f"duplicate content names in {m['@id']}")
    model_of = {}
    for t in twins:
        mid = t["$metadata"]["$model"]
        model_of[t["$dtId"]] = mid
        if mid not in by_id:
            errs.append(f"{t['$dtId']}: unknown model {mid}")
            continue
        props = {c["name"] for c in by_id[mid]["contents"] if c["@type"] == "Property"}
        for k in t:
            if not k.startswith("$") and k not in props:
                errs.append(f"{t['$dtId']}: property {k} not in {mid}")
    if len(model_of) != len(twins):
        errs.append("duplicate $dtId")
    seen = set()
    for r in rels:
        src, tgt = r["$sourceId"], r["$targetId"]
        if src not in model_of or tgt not in model_of:
            errs.append(f"relationship {r['$relationshipId']} has a missing endpoint")
            continue
        decl = [c for c in by_id[model_of[src]]["contents"]
                if c["@type"] == "Relationship" and c["name"] == r["$relationshipName"]]
        if not decl:
            errs.append(f"{r['$relationshipId']}: {r['$relationshipName']} not declared on {model_of[src]}")
        elif decl[0]["target"] != model_of[tgt]:
            errs.append(f"{r['$relationshipId']}: target model mismatch")
        rid = (src, r["$relationshipId"])
        if rid in seen:
            errs.append(f"duplicate relationship id {rid}")
        seen.add(rid)
    return errs


def ndjson_lines(models, twins, rels):
    yield {"Section": "Header"}
    yield {"fileVersion": "1.0.0", "author": "enc-ms-project", "organization": "MENDELU PEF"}
    yield {"Section": "Models"}
    yield from models
    yield {"Section": "Twins"}
    yield from twins
    yield {"Section": "Relationships"}
    for r in rels:  # Import Jobs use $dtId for the source twin
        yield {"$dtId": r["$sourceId"], "$relationshipId": r["$relationshipId"],
               "$targetId": r["$targetId"], "$relationshipName": r["$relationshipName"]}


def write(st, out_dir=None):
    out = (out_dir or OUT) / "adt"
    (out / "models").mkdir(parents=True, exist_ok=True)
    twins, rels = build_graph(st)
    errs = check_graph(MODELS, twins, rels)
    if errs:
        raise RuntimeError("Twin graph is inconsistent:\n" + "\n".join(errs[:20]))
    for m in MODELS:
        name = m["@id"].split(":")[-1].split(";")[0]
        (out / "models" / f"{name}.json").write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
    explorer = {"digitalTwinsFileInfo": {"fileVersion": "1.0.0"},
                "digitalTwinsGraph": {"digitalTwins": twins, "relationships": rels},
                "digitalTwinsModels": MODELS}
    (out / "explorer_import.json").write_text(json.dumps(explorer, ensure_ascii=False), encoding="utf-8")
    with open(out / "bulk_import.ndjson", "w", encoding="utf-8") as f:
        for line in ndjson_lines(MODELS, twins, rels):
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    return twins, rels
