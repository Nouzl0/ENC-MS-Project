"use strict";
const D = JSON.parse(document.getElementById("data").textContent);
const S = D.segments, B = D.buildings, N = S.id.length, NB = B.seg.length;
const prof = D.profile, hr = D.heavyRatio;
const isNight = h => D.periods.night.includes(h), isLegalDay = h => D.periods.legalDay.includes(h);
const SURF = [[0, 0, 0], [1, 1.5, 2], [2, 2.5, 3], [3, 4.5, 6]];  // RLS-90 D_StrO, mirrors noise._SURFACE_TABLE
const log10 = Math.log10, clamp = (x, a, b) => Math.min(b, Math.max(a, x));

// RLS-90 emission at 25 m -- mirrors noise.emission_lm25 (Python is the source of truth)
function lm25(m, p, v, surf) {
  m = Math.max(m, 0.1); p = clamp(p, 0, 100);
  const vc = clamp(v, 30, 130), vt = clamp(v, 30, 80);
  const lm = 37.3 + 10 * log10(m * (1 + 0.082 * p));
  const lc = 27.7 + 10 * log10(1 + Math.pow(0.02 * vc, 3));
  const lt = 23.1 + 12.5 * log10(vt);
  const d = lt - lc;
  const dv = lc - 37.3 + 10 * log10((100 + (Math.pow(10, 0.1 * d) - 1) * p) / (100 + 8.23 * p));
  return lm + dv + surf;
}
const e = x => Math.pow(10, 0.1 * x), db = x => 10 * log10(Math.max(x, 1e-12));
function leq(arr, hours) { let s = 0; for (const h of hours) s += e(arr[h]); return db(s / hours.length); }
const ALL = [...Array(24).keys()];
function periods(arr) {
  const ld = leq(arr, D.periods.day), le = leq(arr, D.periods.evening), ln = leq(arr, D.periods.night);
  return { Ld: ld, Le: le, Ln: ln, L16: leq(arr, D.periods.legalDay), L8: ln,
           Lden: db((12 * e(ld) + 4 * e(le + 5) + 8 * e(ln + 10)) / 24) };
}
// scenario -> per segment hourly levels at the receiver (mirrors simulate.deterministic)
function compute(sc, profile = prof, dayFactor = 1) {
  const hourly = new Array(N), per = new Array(N);
  for (let i = 0; i < N; i++) {
    const a = new Float64Array(24), scope = S.speed[i] <= (sc.scope || 50);
    const dc = -10 * log10(Math.max(S.rec[i], 1) / 25);
    for (let h = 0; h < 24; h++) {
      let v = S.speed[i];
      if (scope && sc.speedCap) v = Math.min(v, sc.speedCap);
      if (scope && sc.nightCap && isNight(h)) v = Math.min(v, sc.nightCap);
      const col = v < 35 ? 0 : v < 45 ? 1 : 2;
      a[h] = lm25(S.aadt[i] * dayFactor * profile[h] * sc.volume, S.heavy[i] * hr[h] * sc.heavy, v, SURF[S.surf[i]][col] + sc.surface) + dc;
    }
    hourly[i] = a; per[i] = periods(a);
  }
  return { hourly, per };
}
const BASE_SC = { speedCap: null, nightCap: null, heavy: 1, surface: 0, volume: 1, scope: 50 };
const base = compute(BASE_SC);
// self-check against the Python model
(function () {
  let worst = 0;
  D.check.idx.forEach((i, k) => { for (const p of ["L16", "L8", "Lden"]) worst = Math.max(worst, Math.abs(base.per[i][p] - D.check[p][k])); });
  (worst < 0.05 ? console.info : console.warn)(`Twin view vs Python model: max difference ${worst.toFixed(3)} dB over ${D.check.idx.length} segments`);
})();

// ---------- state & controls ----------
const $ = id => document.getElementById(id);
$("date").textContent = D.dataDate;
const WEEK = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const DAY_TYPES = ["working", "working", "working", "working", "working", "saturday", "sunday"];
const dayBaselines = new Map(), dayScenarios = new Map();
let limitKey = D.limit, cur = base, scenario = BASE_SC, sel = null, timer = null;
let frame, runBase, runCur;
function updateRun() {
  const step = +$("hour").value, day = Math.floor(step / 24);
  const weekday = (+$("startDay").value + day) % 7, type = DAY_TYPES[weekday];
  const profile = D.dayProfiles[type], factor = D.dayFactors[type];
  const newDay = !frame || frame.type !== type;
  frame = { day, weekday, type, hour: step % 24, profile, factor };
  if ($("metric").value === "hour") {
    if (!dayBaselines.has(type)) dayBaselines.set(type, compute(BASE_SC, profile, factor));
    runBase = dayBaselines.get(type);
    if (cur !== base && !dayScenarios.has(type)) dayScenarios.set(type, compute(scenario, profile, factor));
    runCur = cur === base ? runBase : dayScenarios.get(type);
  }
  return newDay;
}
const hourText = h => `${String(h).padStart(2, "0")}:00`;
const isHourlyView = () => $("metric").value === "hour";
const LIMIT_NAMES = { pre2001: "Roads built before 2001", post2000: "Roads built after 2000 (stricter)" };
for (const [k, l] of Object.entries(D.limits)) {
  const name = `${LIMIT_NAMES[k] || l.label}: ${l.day} dB day / ${l.night} dB night`;
  $("limit").add(new Option(name, k, k === limitKey, k === limitKey));
}
D.scenarios.forEach(s => $("preset").add(new Option(s.name, s.key)));
$("preset").add(new Option("Your own (set on the right)", "custom"));
function readSc() {
  return { speedCap: +$("cap").value || null, nightCap: +$("ncap").value || null, heavy: $("heavy").value / 100,
           surface: +$("surf").value, volume: $("vol").value / 100, scope: 50 };
}
function setSc(s) {
  $("cap").value = s.speedCap || ""; $("ncap").value = s.nightCap || ""; $("heavy").value = Math.round(s.heavy * 100);
  $("surf").value = s.surface; $("vol").value = Math.round((s.volume || 1) * 100);
}
function labels() {
  const time = `Day ${frame.day + 1} of ${$("runDays").value} · ${WEEK[frame.weekday]} ${hourText(frame.hour)}`;
  $("hourLbl").textContent = time;
  $("hour").setAttribute("aria-valuetext", time);
  const pct = v => `${v} %${+v === 100 ? " (today)" : ""}`, surf = +$("surf").value;
  $("heavyLbl").textContent = pct($("heavy").value);
  $("surfLbl").textContent = `${surf > 0 ? "+" : ""}${surf.toFixed(1)} dB${surf === 0 ? " (today)" : ""}`;
  $("volLbl").textContent = pct($("vol").value);
}

// ---------- colour scales (blue sequential ramp; status red for exceedance; blue/red diverging) ----------
const RAMP = ["#b6d5f8", "#84b9f3", "#519ced", "#257de0", "#1b64be", "#0f4a96", "#0e3d7e"];
const DB_BREAKS = [50, 55, 60, 65, 70, 75];
const P_BREAKS = [0.1, 0.3, 0.5, 0.7, 0.9];
const DIV = ["#1b64be", "#519ced", "#9dc8f7", null, "#f5a3a3", "#ec4647", "#b52a2b"];
const DIV_BREAKS = [-3, -1.5, -0.5, 0.5, 1.5, 3];
const dark = () => getComputedStyle(document.querySelector(".viz-root")).colorScheme === "dark";
const css = v => getComputedStyle(document.querySelector(".viz-root")).getPropertyValue(v).trim();
function bin(x, br) { let k = 0; while (k < br.length && x >= br[k]) k++; return k; }
let activeRamp = RAMP;
function rampColor(k, n) { return activeRamp[Math.round(k * (RAMP.length - 1) / n)]; }
function limits() { return D.limits[limitKey]; }
function overOf(per, i) { const l = limits(); return S.assessed[i] ? (per.L16 > l.day ? 1 : 0) + (per.L8 > l.night ? 2 : 0) : -1; }
function value(i) {
  const m = $("metric").value, p = cur.per[i];
  if (m === "hour") return runCur.hourly[i][frame.hour];
  if (m === "prob") return S.pAny ? S.pAny[i] : NaN;
  if (m === "delta") return p.Lden - base.per[i].Lden;
  if (m === "over") return overOf(p, i);
  return p[m];
}
function color(i) {
  const m = $("metric").value, v = value(i);
  if (S.tunnel[i]) return css("--neutral");
  if (m === "prob") return rampColor(bin(v, P_BREAKS), P_BREAKS.length);
  if (m === "delta") { const c = DIV[bin(v, DIV_BREAKS)]; return c || css("--mid"); }
  if (m === "over") return v > 0 ? css("--critical") : css("--neutral");
  return rampColor(bin(v, DB_BREAKS), DB_BREAKS.length);
}
function metricHelp() {
  const l = limits();
  return {
    hour: `Noise at the house fronts in the hour on the time slider. For comparison: limit ${l.day} dB by day, ${l.night} dB at night.`,
    L16: `Average noise from 06:00 to 22:00. The law compares it with the day limit of ${l.day} dB.`,
    L8: `Average noise from 22:00 to 06:00. The law compares it with the night limit of ${l.night} dB.`,
    Lden: "The whole-day average used by EU noise maps, with 5 dB added to the evening and 10 dB to the night.",
    over: "Red: the day or the night level is over the legal limit.",
    prob: `Share of ${D.runs} simulation runs with varied, uncertain inputs in which the street is over the limit (current state).`,
    delta: "How much the whole-day level changes with the measure. Blue: quieter, red: louder.",
  }[$("metric").value];
}
function legend() {
  const m = $("metric").value, el = $("legend");
  $("metricHelp").textContent = metricHelp();
  const ramp = (cols, labs) => `<div><div class="ramp">${cols.map(c => `<span style="background:${c}"></span>`).join("")}</div>` +
    `<div class="ramp-labels">${labs.map(t => `<span>${t}</span>`).join("")}</div></div>`;
  if (m === "over") el.innerHTML = `<span class="key"><span class="sw" style="background:${css("--critical")}"></span>Over the day or night limit</span>` +
    `<span class="key"><span class="sw" style="background:${css("--neutral")}"></span>Below the limit, or no house within 60 m</span>`;
  else if (m === "prob") el.innerHTML = `<span>P(exceed)</span>` + ramp(Array.from({ length: P_BREAKS.length + 1 }, (_, k) => rampColor(k, P_BREAKS.length)), ["<.1", ".1-.3", ".3-.5", ".5-.7", ".7-.9", ">.9"]);
  else if (m === "delta") el.innerHTML = `<span>dB vs now</span>` + ramp(DIV.map(c => c || css("--mid")), ["<-3", "-3", "-1.5", "0", "+1.5", "+3", ">3"]);
  else el.innerHTML = `<span>${m === "hour" ? "Noise in this hour" : "Noise level"}, dB</span>` + ramp(activeRamp, ["<50", "50", "55", "60", "65", "70", "75+"]);
  el.innerHTML += `<span class="key muted">thin line = no house within 60 m</span>`;
}

// ---------- map ----------
const map = L.map("map", { preferCanvas: true, zoomSnap: 0.5 });
// OpenStreetMap tiles, shown in gray (CSS filter) so that the data carry the colour
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors | traffic: BKOM, data.brno.cz | model: ENC-MS project' }).addTo(map);
const renderer = L.canvas({ padding: 0.3, tolerance: 6 });
const lines = S.path.map((p, i) => L.polyline(p, { renderer, weight: S.assessed[i] ? 3.5 : 1.5, opacity: 0.95, lineCap: "round" })
  .on("click", () => select(i)).bindTooltip(() => tipText(i), { sticky: true }).addTo(map));
map.fitBounds(L.featureGroup(lines).getBounds(), { padding: [10, 10] });
const bldLayer = L.layerGroup();
const blds = B.poly.map((p, j) => L.polygon(p, { renderer, weight: 0.5, fillOpacity: 0.75, color: css("--axis") })
  .bindTooltip(() => bldTip(j), { sticky: true }).on("click", () => select(B.seg[j])));
blds.forEach(b => bldLayer.addLayer(b));
const sensorLayer = L.layerGroup(D.sensors.map(s => L.circleMarker([s.lat, s.lon], { radius: 6, weight: 2, color: css("--surface-1"), fillColor: css("--series-2"), fillOpacity: 1 })
  .bindTooltip(`<b>Traffic sensor: ${s.name}</b><br>${s.usable ? `used for the daily profile, ${s.days} valid days, ${s.mean.toLocaleString()} veh/day` : "not used for the profile (too few days on weekends)"}`))).addTo(map);
L.control.layers(null, { "First-row buildings (zoom in)": bldLayer, "Traffic sensors": sensorLayer }, { collapsed: false }).addTo(map);
function syncBuildings() {
  if (map.getZoom() >= 15 && !map.hasLayer(bldLayer)) {
    blds.forEach((b, j) => { b.options.fillColor = bldColor(j); });
    bldLayer.addTo(map);
  } else if (map.getZoom() < 15 && map.hasLayer(bldLayer)) map.removeLayer(bldLayer);
}
map.on("zoomend", syncBuildings);
const f1 = x => Number.isFinite(x) ? x.toFixed(1) : "-";
function tipText(i) {
  const p = cur.per[i];
  if (isHourlyView() && !S.tunnel[i]) return `<b>${S.name[i] || "unnamed road"}</b><br>${WEEK[frame.weekday]} ${hourText(frame.hour)} · ${f1(value(i))} dB at ${S.rec[i]} m`;
  return `<b>${S.name[i] || "unnamed road"}</b><br>${S.aadt[i].toLocaleString()} veh/day, ${S.heavy[i]} % heavy, ${S.speed[i]} km/h` +
    (S.tunnel[i] ? "<br>tunnel" : `<br>Day ${f1(p.L16)} / night ${f1(p.L8)} dB at ${S.rec[i]} m`);
}
// a building's front facade: its segment's level, corrected from the segment's receiver distance to the facade
const facadeDb = j => 10 * log10(S.rec[B.seg[j]] / B.d[j]);
function bldFront(j, per) {
  const p = per[B.seg[j]], dc = facadeDb(j);
  return { L16: p.L16 + dc, L8: p.L8 + dc, Lden: p.Lden + dc };
}
const bldHour = j => runCur.hourly[B.seg[j]][frame.hour] + facadeDb(j);
function bldTip(j) {
  if (isHourlyView()) return `<b>Building ${B.id[j]}</b><br>${WEEK[frame.weekday]} ${hourText(frame.hour)} · ${f1(bldHour(j))} dB at the front facade`;
  const f = bldFront(j, cur.per), l = limits();
  return `<b>Building ${B.id[j]}</b> (${B.h[j]} m)<br>Facade ${B.d[j]} m from ${S.name[B.seg[j]] || "the road"}: day ${f1(f.L16)}, night ${f1(f.L8)} dB` +
    (f.L16 > l.day || f.L8 > l.night ? ` <span class="status"><i>!</i> over the limit</span>` : "") +
    (B.rearLden[j] != null ? `<br>Rear facade Lden ${f1(B.rearLden[j])} dB (current state)${B.rearLden[j] < D.quiet ? ", quiet side" : ""}` : "");
}
function bldColor(j) {
  const m = $("metric").value, f = bldFront(j, cur.per), l = limits();
  if (m === "over") return (f.L16 > l.day || f.L8 > l.night) ? css("--critical") : css("--neutral");
  if (m === "L8") return rampColor(bin(f.L8, DB_BREAKS), DB_BREAKS.length);
  if (m === "Lden" || m === "delta") return rampColor(bin(f.Lden, DB_BREAKS), DB_BREAKS.length);
  if (m === "hour") return rampColor(bin(bldHour(j), DB_BREAKS), DB_BREAKS.length);
  return rampColor(bin(f.L16, DB_BREAKS), DB_BREAKS.length);
}

// ---------- side panel ----------
function counts(state) {
  let seg = 0, bld = 0; const l = limits();
  for (let i = 0; i < N; i++) if (overOf(state.per[i], i) > 0) seg++;
  for (let j = 0; j < NB; j++) { const f = bldFront(j, state.per); if (f.L16 > l.day || f.L8 > l.night) bld++; }
  return { seg, bld };
}
function tiles() {
  const c = counts(cur), b = counts(base), same = cur === base;
  $("tOver").textContent = c.seg.toLocaleString(); $("tBld").textContent = c.bld.toLocaleString();
  const d = (x, y) => same ? "today" : `${x - y >= 0 ? "+" : ""}${(x - y).toLocaleString()} compared with today (${y.toLocaleString()})`;
  $("tOverD").textContent = d(c.seg, b.seg); $("tBldD").textContent = d(c.bld, b.bld);
}
// hourly chart geometry (viewBox units), shared by the chart, its run cursor and its hover
const W = 388, H = 190, PAD = { l: 34, r: 10, t: 10, b: 24 }, HOUR_W = (W - PAD.l - PAD.r) / 24;
const chartX = h => PAD.l + (h + 0.5) * HOUR_W;
function chartSvg(i) {
  const hourly = isHourlyView(), l = limits();
  const a = (hourly ? runBase : base).hourly[i], w = (hourly ? runCur : cur).hourly[i], same = cur === base;
  const lo5 = !hourly && S.p05 ? S.p05[i] : [], hi95 = !hourly && S.p95 ? S.p95[i] : [];
  const vals = [...a, ...w, ...lo5, ...hi95, l.day, l.night];
  const y0 = Math.floor(Math.min(...vals) / 5) * 5 - 5, y1 = Math.ceil(Math.max(...vals) / 5) * 5 + 5;
  const x = chartX, y = v => H - PAD.b - (v - y0) * (H - PAD.t - PAD.b) / (y1 - y0);
  let g = "";
  for (let v = y0; v <= y1; v += 5) g += `<line x1="${PAD.l}" x2="${W - PAD.r}" y1="${y(v)}" y2="${y(v)}" stroke="var(--grid)" stroke-width="1"/><text x="${PAD.l - 5}" y="${y(v) + 4}" text-anchor="end" font-size="10" fill="var(--text-secondary)">${v}</text>`;
  for (let h = 0; h < 24; h += 3) g += `<text x="${x(h)}" y="${H - 8}" text-anchor="middle" font-size="10" fill="var(--text-secondary)">${String(h).padStart(2, "0")}</text>`;
  const path = arr => Array.from(arr, (v, h) => `${h ? "L" : "M"}${x(h).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const band = hi95.length ? `M${x(0)},${y(hi95[0])}` + hi95.map((v, h) => `L${x(h)},${y(v)}`).join("") + [...lo5].reverse().map((v, k) => `L${x(23 - k)},${y(v)}`).join("") + "Z" : "";
  const step = ALL.map(h => isLegalDay(h) ? l.day : l.night).map((v, h) => `${h ? "L" : "M"}${(x(h) - HOUR_W / 2).toFixed(1)},${y(v).toFixed(1)}L${(x(h) + HOUR_W / 2).toFixed(1)},${y(v).toFixed(1)}`).join("");
  return `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Hourly noise level">${g}
    ${band ? `<path d="${band}" fill="var(--wash)"/>` : ""}
    <path d="${step}" fill="none" stroke="var(--critical)" stroke-width="1.5"/>
    <text x="${PAD.l + 4}" y="${y(l.day) - 4}" text-anchor="start" font-size="10" fill="var(--text-secondary)">limit ${l.day} / ${l.night} dB</text>
    <path d="${path(a)}" fill="none" stroke="var(--series-1)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    ${same ? "" : `<path d="${path(w)}" fill="none" stroke="var(--series-2)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>`}
    ${hourly ? `<line id="runCursor" y1="${PAD.t}" y2="${H - PAD.b}" stroke="var(--text-secondary)" stroke-dasharray="3 3"/>` : ""}
    <line id="xh" y1="${PAD.t}" y2="${H - PAD.b}" stroke="var(--axis)" stroke-width="1" visibility="hidden"/>
    <rect x="${PAD.l}" y="${PAD.t}" width="${W - PAD.l - PAD.r}" height="${H - PAD.t - PAD.b}" fill="transparent" id="hit"/></svg>`;
}
function updateStreetFrame() {
  if (sel === null || !isHourlyView()) return;
  const x = chartX(frame.hour);
  $("runCursor").setAttribute("x1", x);
  $("runCursor").setAttribute("x2", x);
  $("roadFrame").textContent = `${WEEK[frame.weekday]} ${hourText(frame.hour)} · ${f1(value(sel))} dB`;
}
function select(i) {
  sel = i;
  const p = cur.per[i], b = base.per[i], same = cur === base;
  const nb = B.seg.filter(s => s === i).length;
  const st = S.tunnel[i] ? "tunnel – not compared with the limit" : !S.assessed[i] ? "no house within 60 m – not compared with the limit" :
    (overOf(p, i) > 0 ? `<span class="status"><i>!</i> over the limit (${overOf(p, i) === 3 ? "day and night" : overOf(p, i) === 1 ? "day" : "night"})</span>` : "below the limit");
  const prob = S.pAny ? `${Math.round(S.pAny[i] * 100)} % (day ${Math.round(S.pDay[i] * 100)} %, night ${Math.round(S.pNight[i] * 100)} %)` : "-";
  const hourly = isHourlyView();
  $("detail").innerHTML = `<h2>${S.name[i] || "Unnamed road"} <span class="muted">${S.id[i]}</span></h2>
   ${hourly ? `<p id="roadFrame" class="sub"></p>` : ""}
   <div class="legend"><span class="key"><span class="sw now"></span>Current state</span>
   ${same ? "" : `<span class="key"><span class="sw measure"></span>With the measure</span>`}
   ${!hourly && S.p05 ? `<span class="key"><span class="sw band"></span>Uncertainty (5–95 %)</span>` : ""}
   <span class="key"><span class="sw limit"></span>Limit</span></div>
   <div id="chart">${chartSvg(i)}<div id="tip"></div></div>
   <table><tr><th>Average day</th><th>today</th>${same ? "" : "<th>with measure</th>"}</tr>
   ${["L16", "L8", "Lden"].map(k => `<tr><td>${{ L16: "Day level (06–22)", L8: "Night level (22–06)", Lden: "Whole-day level (Lden)" }[k]}</td><td>${f1(b[k])}</td>${same ? "" : `<td>${f1(p[k])}</td>`}</tr>`).join("")}</table>
   <p class="facts">${st}<br><span class="muted">Chance of being over the limit today:</span> ${prob}<br>
   <span class="muted">Traffic:</span> ${S.aadt[i].toLocaleString()} veh/day, ${S.heavy[i]} % trucks and buses, limit ${S.speed[i]} km/h, ${S.surfName[i]}<br>
   <span class="muted">Nearest houses:</span> ${S.assessed[i] ? `${S.rec[i]} m from the road axis, ${nb} first-row building${nb === 1 ? "" : "s"}` : "-"}<br>
   <span class="muted">Official noise map 2022 (Lden) at the facade:</span> ${S.band[i]} dB</p>`;
  const svg = $("chart").querySelector("svg"), hit = svg.querySelector("#hit"), xh = svg.querySelector("#xh"), tip = $("tip");
  hit.addEventListener("mousemove", ev => {
    const r = svg.getBoundingClientRect(), sx = (ev.clientX - r.left) * W / r.width;
    const h = clamp(Math.floor((sx - PAD.l) / HOUR_W), 0, 23), X = chartX(h);
    xh.setAttribute("x1", X); xh.setAttribute("x2", X); xh.setAttribute("visibility", "visible");
    tip.style.display = "block"; tip.style.left = `${Math.min(ev.clientX - r.left + 12, r.width - 150)}px`; tip.style.top = "8px";
    const a = hourly ? runBase : base, w = hourly ? runCur : cur;
    const flow = S.aadt[i] * (hourly ? frame.factor * frame.profile[h] : prof[h]);
    tip.innerHTML = `<b>${hourText(h)}–${hourText(h + 1)}</b><br>Current state ${f1(a.hourly[i][h])} dB` +
      (cur === base ? "" : `<br>Measure ${f1(w.hourly[i][h])} dB`) + (!hourly && S.p05 ? `<br>5-95 %: ${f1(S.p05[i][h])}-${f1(S.p95[i][h])}` : "") +
      `<br>Baseline ${Math.round(flow).toLocaleString()} veh/h`;
  });
  hit.addEventListener("mouseleave", () => { xh.setAttribute("visibility", "hidden"); tip.style.display = "none"; });
  lines.forEach((ln, k) => ln.setStyle({ weight: k === i ? 7 : S.assessed[k] ? 3.5 : 1.5 }));
  updateStreetFrame();
}
function scTable() {
  const rows = D.scenarios.map(s => `<tr class="click" data-k="${s.key}"><td>${s.name}</td><td>${s.over_any}</td>
    <td>${s.mc_mean == null ? "-" : `${Math.round(s.mc_mean)} <span class="muted">(${Math.round(s.mc_p05)}-${Math.round(s.mc_p95)})</span>`}</td>
    <td>${s.buildings_over}</td><td>${s.d_lden.toFixed(1)}</td></tr>`).join("");
  $("scTable").innerHTML = `<table><tr><th>Measure</th><th>Segments over</th><th>With uncertainty (5–95 %)</th><th>Buildings over</th><th>Lden change (dB)</th></tr>${rows}</table>
   <p class="muted">Limit ${D.limits[D.limit].day} / ${D.limits[D.limit].night} dB. Uncertainty from ${D.runs} simulation runs. Click a row to try the measure on the map.</p>`;
  $("scTable").querySelectorAll("tr.click").forEach(tr => tr.onclick = () => { $("preset").value = tr.dataset.k; preset(); });
}
function topTable() {
  const idx = [...Array(N).keys()].filter(i => S.assessed[i]).sort((a, b) => cur.per[b].L8 - cur.per[a].L8);
  const seen = new Set(), rows = [];
  for (const i of idx) { const k = S.name[i] || S.id[i]; if (seen.has(k)) continue; seen.add(k); rows.push(i); if (rows.length === 25) break; }
  $("topTable").innerHTML = `<table><tr><th>Street (loudest segment)</th><th>Day</th><th>Night</th><th>P(exceed)</th></tr>` +
    rows.map(i => `<tr class="click" data-i="${i}"><td>${S.name[i] || S.id[i]}</td><td>${f1(cur.per[i].L16)}</td><td>${f1(cur.per[i].L8)}</td><td>${S.pAny ? Math.round(S.pAny[i] * 100) + " %" : "-"}</td></tr>`).join("") + "</table>";
  $("topTable").querySelectorAll("tr.click").forEach(tr => tr.onclick = () => { const i = +tr.dataset.i; select(i); map.fitBounds(lines[i].getBounds(), { maxZoom: 16 }); });
}
function repaint(frameOnly = false) {
  const profileChanged = updateRun();
  activeRamp = dark() ? [...RAMP].reverse() : RAMP;
  labels();
  lines.forEach((ln, i) => { const fill = color(i); if (ln.options.color !== fill) ln.setStyle({ color: fill }); });
  const showBuildings = map.hasLayer(bldLayer);
  if (!frameOnly || showBuildings) blds.forEach((b, j) => {
    const fill = bldColor(j);
    if (b.options.fillColor !== fill) b.setStyle({ fillColor: fill });
  });
  if (frameOnly) {
    if (profileChanged && sel !== null) select(sel);
    else updateStreetFrame();
    return;
  }
  legend();
  tiles(); topTable();
  if (sel !== null) select(sel);
}
function recompute() {
  scenario = readSc();
  const isBase = !scenario.speedCap && !scenario.nightCap && scenario.heavy === 1 && scenario.surface === 0 && scenario.volume === 1;
  dayScenarios.clear();
  cur = isBase ? base : compute(scenario);
  repaint();
}
function preset() {
  const k = $("preset").value; if (k === "custom") return;
  setSc(D.scenarios.find(s => s.key === k));
  recompute();
}
for (const id of ["cap", "ncap", "heavy", "surf", "vol"]) $(id).addEventListener("input", () => { $("preset").value = "custom"; recompute(); });
$("preset").addEventListener("change", preset);
$("reset").addEventListener("click", () => { $("preset").value = "baseline"; preset(); });
$("limit").addEventListener("change", () => { limitKey = $("limit").value; repaint(); });
$("metric").addEventListener("change", () => { stopPlayback(); repaint(); });
function stopPlayback() {
  clearInterval(timer);
  timer = null;
  $("play").textContent = +$("hour").value === +$("hour").max ? "Replay run" : "Play run";
}
function showRun() {
  const wasHourly = isHourlyView();
  $("metric").value = "hour";
  repaint(wasHourly);
}
$("hour").addEventListener("input", () => { stopPlayback(); showRun(); });
$("restart").addEventListener("click", () => { $("hour").value = 0; stopPlayback(); showRun(); });
$("runDays").addEventListener("change", () => {
  const end = +$("runDays").value * 24 - 1;
  const step = Math.min(+$("hour").value, end);
  $("hour").max = end;
  $("hour").value = step;
  stopPlayback(); showRun();
});
$("startDay").addEventListener("change", () => { stopPlayback(); showRun(); });
$("play").addEventListener("click", () => {
  if (timer) { stopPlayback(); return; }
  if (+$("hour").value === +$("hour").max) $("hour").value = 0;
  showRun();
  $("play").textContent = "Pause run";
  timer = setInterval(() => {
    $("hour").value = +$("hour").value + 1;
    repaint(true);
    if (+$("hour").value === +$("hour").max) stopPlayback();
  }, 350);
});
$("preset").value = "baseline";
scTable(); repaint(); syncBuildings();
// deep links: report.html#preset=night30&metric=over&hour=22&seg=seg1234&limit=post2000
(function () {
  const q = new URLSearchParams(location.hash.slice(1));
  if (q.get("limit") && D.limits[q.get("limit")]) { limitKey = q.get("limit"); $("limit").value = limitKey; }
  if (q.get("preset") && D.scenarios.some(s => s.key === q.get("preset"))) { $("preset").value = q.get("preset"); preset(); }
  if (q.get("hour")) $("hour").value = clamp(+q.get("hour") || 0, 0, 23);
  if ([...$("metric").options].some(o => o.value === q.get("metric"))) $("metric").value = q.get("metric");
  repaint();
  const i = S.id.indexOf(q.get("seg"));
  if (i >= 0) { select(i); map.fitBounds(lines[i].getBounds(), { maxZoom: 16 }); }
})();
