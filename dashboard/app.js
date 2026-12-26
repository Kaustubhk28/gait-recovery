"use strict";
const D = window.GAIT;
const PACE = 0, BALANCE = 1, IGNORING = 2, SAME = 3;          // positions in every score list
const VERDICT = { b: "Clearly better", n: "No clear change", w: "Clearly worse" };
const said = (verdict, m) => m === PACE ? { b: "Clearly faster", n: "No clear change", w: "Clearly slower" }[verdict] : VERDICT[verdict];
const LIMIT = D.measures.map(m => D.changeLimit[m][0]);
const MEASURES = [
  ["Walking pace", "Time the injured foot is on the ground", v => `${v} ms`],
  ["Left and right difference", "Average gap, as a share of body weight", v => `${v.toFixed(1)}%`],
  ["Step shape, ignoring pace", "Distance from healthy people at their usual pace. About 1 is typical", v => v.toFixed(2)],
  ["Step shape, same pace", "Distance from healthy people at the patient's pace. About 1 is typical", v => v.toFixed(2)],
];
const $ = id => document.getElementById(id);
const number = n => n.toLocaleString("en-US");
const share = (n, of) => `${Math.round(100 * n / of)}%`;
const first = (p, m) => p.scores[0][m], last = (p, m) => p.scores[p.scores.length - 1][m];
const change = (p, m) => Math.log(first(p, m) / last(p, m));     // above 0 is an improvement

function el(tag, attributes = {}, ...children) {
  const svg = ["svg", "g", "path", "line", "circle", "text", "rect"].includes(tag);
  const node = svg ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) name.startsWith("on") ? node.addEventListener(name.slice(2), value) : node.setAttribute(name, value);
  node.append(...children);
  return node;
}
const draw = (width, height, label, ...children) => el("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": label }, ...children);
const text = (x, y, words, more = {}) => el("text", { x, y, ...more }, words);

const tip = $("tip");
function showTip(event, title, ...lines) {
  tip.replaceChildren(el("b", {}, title), ...lines.map(line => el("div", {}, line)));
  tip.hidden = false;
  const box = tip.getBoundingClientRect(), gap = 14;
  tip.style.left = `${Math.max(8, Math.min(event.clientX + gap, innerWidth - box.width - 8))}px`;
  tip.style.top = `${event.clientY + gap + box.height > innerHeight ? Math.max(8, event.clientY - gap - box.height) : event.clientY + gap}px`;
}
const hideTip = () => { tip.hidden = true; };
addEventListener("scroll", hideTip, { passive: true });

// ---- what is being looked at
const GROUPS = [
  ["everyone", "Everyone", () => true],
  ["dropped", "Only better when pace is ignored", p => p.verdicts[IGNORING] === "b" && p.verdicts[SAME] !== "b"],
  ["better", "Clearly better at the same pace", p => p.verdicts[SAME] === "b"],
  ["same", "No clear change at the same pace", p => p.verdicts[SAME] === "n"],
  ["worse", "Clearly worse at the same pace", p => p.verdicts[SAME] === "w"],
];
const now = { compare: IGNORING, injury: "all", group: "everyone", patient: null };
const inInjury = p => now.injury === "all" || p.injury === now.injury;
const shown = () => D.patients.filter(p => inInjury(p) && GROUPS.find(g => g[0] === now.group)[2](p));

// Open on the clearest example: much faster, better when pace is ignored, unchanged at the same pace.
now.patient = D.patients.filter(p => p.verdicts[PACE] === "b" && p.verdicts[IGNORING] === "b" && p.verdicts[SAME] === "n")
  .sort((a, b) => (change(b, IGNORING) - 3 * Math.abs(change(b, SAME))) - (change(a, IGNORING) - 3 * Math.abs(change(a, SAME))))[0] || D.patients[0];

// ---- every patient
const S = { w: 560, h: 440, left: 96, right: 92, top: 12, bottom: 52, x: [-0.27, 0.45], y: [-1.15, 1.6] };
const sx = v => S.left + (Math.max(S.x[0], Math.min(S.x[1], v)) - S.x[0]) / (S.x[1] - S.x[0]) * (S.w - S.left - S.right);
const sy = v => S.h - S.bottom - (Math.max(S.y[0], Math.min(S.y[1], v)) - S.y[0]) / (S.y[1] - S.y[0]) * (S.h - S.top - S.bottom);
const dots = new Map();
let ring, limits;

function drawScatter() {
  S.w = Math.max(300, Math.round($("scatter").clientWidth));
  const small = S.w < 460, grid = [];
  S.h = small ? 380 : 440; S.right = small ? 6 : 92;
  dots.clear();
  for (const [value, label] of [[Math.log(4), "4 times closer"], [Math.log(2), "Twice as close"], [0, "No change"], [-Math.log(2), "Twice as far"]])
    grid.push(el("line", { class: "grid", x1: S.left, x2: S.w - S.right, y1: sy(value), y2: sy(value) }), text(S.left - 8, sy(value) + 4, label, { "text-anchor": "end" }));
  for (const [value, label] of [[Math.log(.8), small ? "Slower" : "20% slower"], [0, "Same"], [Math.log(1.2), "20%"], [Math.log(1.4), small ? "40%" : "40% faster"]])
    grid.push(el("line", { class: "grid", x1: sx(value), x2: sx(value), y1: S.top, y2: S.h - S.bottom }), text(sx(value), S.h - S.bottom + 18, label, { "text-anchor": "middle" }));
  grid.push(text((S.left + S.w - S.right) / 2, S.h - 8, "Change in walking pace (right is faster)", { "text-anchor": "middle" }));
  for (const p of D.patients) {
    const dot = el("circle", { class: "dot", r: 4, cx: sx(change(p, PACE)) });
    dots.set(p, dot);
  }
  ring = el("circle", { class: "chosen", r: 7.5 });
  limits = el("g");
  const chart = draw(S.w, S.h, "Each dot is a patient. Right is faster walking, up is closer to healthy.", ...grid, el("g", {}, ...dots.values()), limits, ring);
  const nearest = event => {
    const box = chart.getBoundingClientRect(), x = (event.clientX - box.left) * S.w / box.width, y = (event.clientY - box.top) * S.h / box.height;
    let best = null, reach = 18 ** 2;
    for (const p of shown()) {
      const d = (sx(change(p, PACE)) - x) ** 2 + (sy(change(p, now.compare)) - y) ** 2;
      if (d < reach) { reach = d; best = p; }
    }
    return best;
  };
  chart.addEventListener("pointermove", event => {
    const p = nearest(event);
    chart.style.cursor = p ? "pointer" : "";
    if (!p) return hideTip();
    showTip(event, `Patient ${p.id}, ${p.injury}`, `Time on the ground: ${first(p, PACE)} to ${last(p, PACE)} ms`,
      `Distance from healthy: ${first(p, now.compare).toFixed(2)} to ${last(p, now.compare).toFixed(2)}`, VERDICT[p.verdicts[now.compare]]);
  });
  chart.addEventListener("pointerleave", hideTip);
  chart.addEventListener("click", event => { const p = nearest(event); if (p) { now.patient = p; hideTip(); update(); } });
  $("scatter").replaceChildren(chart);
}

function updateScatter(list) {
  $("count").textContent = list.length === 1 ? "1 patient" : list.length ? `${number(list.length)} patients` : "No patients match";
  const visible = new Set(list), limit = LIMIT[now.compare];
  for (const [p, dot] of dots) {
    dot.setAttribute("class", `dot ${p.verdicts[now.compare]}${visible.has(p) ? "" : " away"}`);
    const y = sy(change(p, now.compare));
    dot.setAttribute("cy", y); dot.style.cy = `${y}px`;
  }
  ring.setAttribute("cx", sx(change(now.patient, PACE)));
  const y = sy(change(now.patient, now.compare));
  ring.setAttribute("cy", y); ring.style.cy = `${y}px`;
  limits.replaceChildren(...[[limit, "Clearly better", -6], [-limit, "Clearly worse", 16]].flatMap(([value, words, shift]) => [
    el("line", { class: "limit", x1: S.left, x2: S.w - S.right, y1: sy(value), y2: sy(value) }),
    ...(S.right > 50 ? [text(S.w - S.right + 6, sy(value) + shift, words)] : [])]));
}

// ---- one patient
function healthyBand(ms, barefoot) {
  const pace = (Math.max(D.paceLimits[0], Math.min(D.paceLimits[1], ms)) - 700) / 100;
  return D.healthyStep.map(([base, p1, p2, bare, s0, s1, average, spread]) => {
    const [middle, sd] = now.compare === IGNORING ? [average, spread] : [base + p1 * pace + p2 * pace * pace + (barefoot ? bare : 0), Math.max(.01, s0 + s1 * pace)];
    return [middle - 1.96 * sd, middle + 1.96 * sd];
  });
}

function stepChart(title, curves, ms, barefoot, axis) {
  const W = Math.max(140, Math.round(($("steps").clientWidth - 16) / 2)), H = 210, left = axis ? 40 : 8, top = 8, bottom = 38, most = 1.45;
  const x = i => left + i / 50 * (W - left - 6), y = v => top + (most - v) / most * (H - top - bottom);
  const line = values => values.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("");
  const band = healthyBand(ms, barefoot);
  const legs = curves.map(curve => curve.map(v => v / 1000));
  const grid = [0, .5, 1].flatMap(v => [el("line", { class: "grid", x1: left, x2: W - 6, y1: y(v), y2: y(v) }), ...(axis ? [text(left - 6, y(v) + 4, `${v * 100}%`, { "text-anchor": "end" })] : [])]);
  const cross = el("line", { class: "cross", y1: top, y2: H - bottom, visibility: "hidden" });
  const chart = draw(W, H, `${title}: force under each foot through a step, against healthy people`,
    el("path", { class: "healthy", d: line(band.map(b => Math.max(0, b[0]))) + [...band].reverse().map((b, i) => `L${x(50 - i).toFixed(1)} ${y(b[1]).toFixed(1)}`).join("") + "Z" }),
    ...grid, el("path", { class: "leg other", d: line(legs[1]) }), el("path", { class: "leg injured", d: line(legs[0]) }), cross,
    text(left, H - bottom + 16, "Heel down"), text(W - 6, H - bottom + 16, "Toe off", { "text-anchor": "end" }));
  chart.addEventListener("pointermove", event => {
    const box = chart.getBoundingClientRect(), i = Math.round(((event.clientX - box.left) * W / box.width - left) / (W - left - 6) * 50);
    if (i < 0 || i > 50) return;
    cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
    const percent = v => `${Math.round(100 * v)}%`;
    showTip(event, `${i * 2}% of the way through the step`, `Injured leg: ${percent(legs[0][i])} of body weight`, `Other leg: ${percent(legs[1][i])}`,
      `Healthy people: ${percent(Math.max(0, band[i][0]))} to ${percent(band[i][1])}`);
  });
  chart.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
  return el("div", {}, el("h4", {}, title), chart);
}

function spark(p, m) {
  const W = 96, H = 34, values = p.scores.map(v => Math.log(v[m])), start = values[0], limit = LIMIT[m];
  const low = Math.min(start - limit, ...values), high = Math.max(start + limit, ...values), days = p.days[p.days.length - 1];
  const x = i => 3 + p.days[i] / days * (W - 7), y = v => 3 + (high - v) / (high - low) * (H - 6);
  return draw(W, H, `${MEASURES[m][0]} at each of ${values.length} visits`,
    el("rect", { class: "zone", x: 0, width: W, y: y(start + limit), height: y(start - limit) - y(start + limit) }),
    el("path", { class: "spark", d: values.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("") }),
    el("circle", { class: "spark-end", r: 3, cx: x(values.length - 1), cy: y(values[values.length - 1]) }));
}

function updatePatient(list) {
  const p = now.patient, days = p.days[p.days.length - 1];
  $("who").textContent = `Patient ${p.id}: ${p.injury} injury, ${p.side} side`;
  $("about").textContent = `${p.scores.length} visits over ${days} days`;
  $("is-normal").textContent = { "11": "Inside the normal range at both visits.", "01": "Outside the normal range at first, inside it by the last visit.",
    "10": "Inside the normal range at first, outside it at the last visit.", "00": "Outside the normal range at both visits." }[p.normal.join("")];
  $("steps").replaceChildren(stepChart("First visit", p.first, first(p, PACE), p.barefoot, true), stepChart(`Last visit, day ${days}`, p.last, last(p, PACE), p.barefoot, false));
  $("measures").replaceChildren(
    el("thead", {}, el("tr", {}, ...["Measure", "First to last"].map(t => el("th", { scope: "col" }, t)), el("th", { scope: "col", class: "trend" }, "Every visit"), el("th", { scope: "col" }, "Result"))),
    el("tbody", {}, ...MEASURES.map(([name, note, show], m) => el("tr", m === now.compare ? { class: "in-use" } : {},
      el("th", { scope: "row" }, name, el("small", {}, note)), el("td", {}, `${show(first(p, m))} to ${show(last(p, m))}`),
      el("td", { class: "trend" }, spark(p, m)), el("td", {}, el("span", { class: `verdict ${p.verdicts[m]}` }, said(p.verdicts[m], m)))))));
  $("previous").disabled = $("next").disabled = !list.length || (list.length === 1 && list[0] === p);
}
function move(by) {
  const list = shown(), at = list.indexOf(now.patient);
  now.patient = at < 0 ? list[by > 0 ? 0 : list.length - 1] : list[(at + by + list.length) % list.length];
  update();
}

// ---- the results in short, worked out from the same numbers as the charts
const results = (id, rows) => $(id).replaceChildren(...rows.map(([found, because]) => el("li", {}, el("h3", {}, found), el("p", {}, because))));
function walkingResults() {
  const [, , patients, better, , worse] = D.summary.find(r => r[0] === "all" && r[1] === "pattern"), looked = D.patients.filter(p => p.verdicts[IGNORING] === "b");
  const dropped = looked.filter(p => p.verdicts[SAME] !== "b").length, [, , before, after, , reached] = D.normal.find(r => r[0] === "all"), [, , second] = D.healthyCheck;
  results("walking-results", [
    [`${share(better, patients)} of patients clearly got better`, `${number(better)} of ${number(patients)} improved by more than normal week-to-week variation, and ${number(worse)} got clearly worse. For the rest, the change was too small to be sure.`],
    ["Walking faster can look like recovery", `${number(looked.length)} patients look clearly better if you ignore how fast they walk. Compared at the same pace, ${number(dropped)} of them (${share(dropped, looked.length)}) no longer do.`],
    ["Better doesn't always mean normal", `${share(after, patients)} of patients were in the normal range at their last visit, up from ${share(before, patients)}. But ${number(better - reached)} of the ${number(better)} who clearly got better still weren't.`],
    ["One lab's normal isn't another's", `The normal range should flag 5% of healthy steps. In a second lab it flagged ${share(second[3], 1)}, so it needs checking before anyone uses it somewhere new.`],
  ]);
}

// ---- the sentence and the table
function updateWords(list) {
  const people = D.patients.filter(inInjury), better = m => people.filter(p => p.verdicts[m] === "b");
  const ignoring = better(IGNORING), dropped = ignoring.filter(p => p.verdicts[SAME] !== "b"), faster = dropped.filter(p => p.verdicts[PACE] === "b");
  const who = now.injury === "all" ? "patients" : `${now.injury} patients`;
  $("result").replaceChildren(...(now.compare === IGNORING
    ? [el("strong", {}, `${number(ignoring.length)} of ${number(people.length)} ${who} look clearly better`), ` (${share(ignoring.length, people.length)}). This comparison ignores how fast each patient walks.`]
    : [el("strong", {}, `${number(dropped.length)} of those ${number(ignoring.length)} no longer look clearly better`), ` (${share(dropped.length, ignoring.length)}), and ${number(faster.length)} of them had simply become clearly faster. Counted this way, ${number(better(SAME).length)} of ${number(people.length)} ${who} are clearly better (${share(better(SAME).length, people.length)}).`]));
  updateTable(list);
}
function updateTable(list) {
  if (!$("as-table").open) return;
  const heads = ["Patient", "Injury", "Visits", "Days", "Time on ground (ms)", "Ignoring pace", "Same pace"];
  $("as-table").querySelector(".scroll").replaceChildren(el("table", {}, el("thead", {}, el("tr", {}, ...heads.map(h => el("th", { scope: "col" }, h)))),
    el("tbody", {}, ...list.map(p => el("tr", {}, el("td", {}, el("button", { type: "button", onclick: () => { now.patient = p; update(); } }, String(p.id))),
      ...[p.injury, p.scores.length, p.days[p.days.length - 1], `${first(p, PACE)} to ${last(p, PACE)}`, VERDICT[p.verdicts[IGNORING]], VERDICT[p.verdicts[SAME]]].map(v => el("td", {}, String(v))))))));
}

// ---- four ways to judge
function updateBars() {
  const injury = $("bar-injury").value;
  $("bars").replaceChildren(...MEASURES.map(([name, note], m) => {
    const [, , patients, ...counts] = D.summary.find(row => row[0] === injury && row[1] === D.measures[m]);
    const parts = [["better", "Clearly better"], ["same", "No clear change"], ["worse", "Clearly worse"]];
    return el("div", { class: "bar-row" }, el("div", {}, el("h3", {}, name), el("small", {}, note)),
      el("div", { class: "bar", role: "img", "aria-label": parts.map(([, label], i) => `${label}: ${share(counts[i], patients)}`).join(", ") },
        ...parts.map(([kind, label], i) => el("div", { class: kind, style: `flex:${counts[i]} 0 0`, onpointermove: e => showTip(e, label, `${number(counts[i])} of ${number(patients)} patients`), onpointerleave: hideTip },
          counts[i] / patients >= .07 ? share(counts[i], patients) : ""))));
  }));
}

// ---- better or normal
function drawNormal() {
  const row = key => D.normal.find(r => r[0] === key), [, patients, before, after, better, reached] = row("all");
  $("normal-words").textContent = `At their last visit, ${share(after, patients)} of patients walked the way healthy people do at the same pace, up from ${share(before, patients)} at the first. `
    + `Of the ${number(better)} who are clearly better, ${number(reached)} are now in the normal range. The other ${number(better - reached)} have improved but aren't there yet.`;
  const W = Math.max(300, Math.round($("normal-chart").clientWidth)), small = W < 560, left = small ? 62 : 110, right = small ? 14 : 30, gap = 40, H = 5 * gap + 34;
  const x = v => left + v * (W - left - right), parts = [];
  for (const v of [0, .25, .5, .75, 1]) parts.push(el("line", { class: "grid", x1: x(v), x2: x(v), y1: 6, y2: H - 28 }), text(x(v), H - 8, `${v * 100}%`, { "text-anchor": "middle" }));
  [["all", "Everyone"], ["hip", "Hip"], ["knee", "Knee"], ["ankle", "Ankle"], ["heel", "Heel"]].forEach(([key, label], i) => {
    const [, all, first, last] = row(key), y = 26 + i * gap, tell = { onpointerleave: hideTip,
      onpointermove: e => showTip(e, label === "Everyone" ? "All patients" : `${label} injuries`, `First visit: ${number(first)} of ${number(all)} in the normal range`, `Last visit: ${number(last)} of ${number(all)}`) };
    parts.push(el("g", tell, el("rect", { class: "catch", x: 0, y: y - gap / 2, width: W, height: gap }), text(left - 12, y + 5, label, { "text-anchor": "end", class: "strong" }),
      el("line", { class: "between", x1: x(first / all), x2: x(last / all), y1: y, y2: y }), el("circle", { class: "from", cx: x(first / all), cy: y, r: 6 }), el("circle", { class: "to", cx: x(last / all), cy: y, r: 7 }),
      text(x(first / all) - 12, y + 5, share(first, all), { "text-anchor": "end" }), text(x(last / all) + 12, y + 5, share(last, all), { class: "strong" })));
  });
  $("normal-chart").replaceChildren(draw(W, H, "Share of patients inside the normal range at the first and last visit, by injury", ...parts));

  const bars = (rows, most, show) => rows.map(([label, value]) => el("div", { class: "alarm wide" }, el("span", {}, label), el("div", {}, el("i", { style: `width:${80 * value / most}%` }), show(value))));
  const known = D.whatMatters, at = Object.fromEntries(known), labels = ["Nothing", "Walking pace", "and shoes", "and sex", "and age"];
  $("what-matters").replaceChildren(...bars(known.map(([, miss], i) => [labels[i], miss]), known[0][1], v => `${v.toFixed(1)}%`));          // each row also knows everything above it
  $("matters-words").textContent = `Pace matters by far the most. Once pace, shoes and sex are known, age ${at.Sex - at.Age < .05 ? "adds almost nothing" : "still helps a little"}. That matters because the healthy people are younger than the patients.`;
  const [, same, second] = D.healthyCheck;
  $("other-lab").replaceChildren(...bars([["Same lab, barefoot", same[3]], ["Second lab, barefoot", second[3]]], .25, v => `${Math.round(100 * v)}%`));
  $("lab-words").textContent = `No. ${number(second[1])} healthy people from a second lab were tried against it, and 1 in ${Math.round(1 / second[3])} of their steps was wrongly called not normal. A normal range needs checking before it's used somewhere new.`;
}

// ---- machine learning
function drawModels() {
  const [ignoring, , , both] = D.models, percent = v => `${Math.round(100 * v)}%`;
  $("auc").textContent = percent(ignoring[3]);
  $("models").replaceChildren(...[["Model that ignores pace", ignoring], ["Model that compares at the same pace", both]].map(([title, row]) =>
    el("div", {}, el("h4", {}, title), ...[["Walking slowly", 5], ["At their own pace", 6], ["Walking fast", 7]].map(([label, at]) =>
      el("div", { class: "alarm" }, el("span", {}, label), el("div", {}, el("i", { style: `width:${80 * row[at]}%` }), percent(row[at]))))
      .concat(el("p", { class: "note" }, `Finds ${percent(row[4])} of patients`)))));
  $("model-note").textContent = `${number(ignoring[1])} patients and the same ${ignoring[2]} healthy people at three paces. Both models are set to be wrong about 1 in 10 healthy people at their own pace. `
    + `Matching pace has a cost: false alarms among fast walkers go from ${percent(ignoring[7])} to ${percent(both[7])}.`;
}

function update() {
  const list = shown();
  updateScatter(list); updatePatient(list); updateWords(list);
}

// ---- start
const fill = { patients: D.patients.length, healthy: D.healthyPeople, pairs: D.changeLimit.pattern[1] };
for (const node of document.querySelectorAll("[data-fill]")) node.textContent = number(fill[node.dataset.fill]);
const injuries = [["all", "All"], ["hip", "Hip"], ["knee", "Knee"], ["ankle", "Ankle"], ["heel", "Heel"]];
for (const id of ["injury", "bar-injury"]) $(id).append(...injuries.map(([value, label]) => el("option", { value }, label)));
$("group").append(...GROUPS.map(([value, label]) => el("option", { value }, label)));
$("checks").append(el("thead", {}, el("tr", {}, ...["Found", "How many", "What happens"].map(h => el("th", { scope: "col" }, h)))),
  el("tbody", {}, ...D.checks.map(row => el("tr", {}, ...row.map(v => el("td", {}, typeof v === "number" ? number(v) : v))))));
for (const input of document.querySelectorAll("[name=compare]")) input.addEventListener("change", () => { now.compare = Number(input.value); update(); });
for (const id of ["injury", "group"]) $(id).addEventListener("change", event => {
  now[id] = event.target.value;
  const list = shown();
  if (list.length && !list.includes(now.patient)) now.patient = list[0];
  update();
});
$("bar-injury").addEventListener("change", updateBars);
$("previous").addEventListener("click", () => move(-1));
$("next").addEventListener("click", () => move(1));
$("as-table").addEventListener("toggle", () => updateTable(shown()));
document.querySelector("[name=compare][value='2']").checked = true;
walkingResults(); updateBars(); drawModels();

// ---- two parts, one page. The camera part's data is loaded the first time someone opens it.
const drawWalking = () => { drawScatter(); update(); drawNormal(); };
function loadCamera() {
  if (window.CAMERA) return drawCamera();
  const data = el("script", { src: "camera-data.js" });
  data.addEventListener("load", drawCamera);
  data.addEventListener("error", () => { $("camera-result").textContent = "The recordings didn't load. Reload the page to try again."; });
  document.body.append(data);
}
function open() {
  const camera = location.hash === "#camera";
  $("walking").hidden = camera; $("camera").hidden = !camera;
  for (const link of document.querySelectorAll("nav a")) link.hash === (camera ? "#camera" : "#walking") ? link.setAttribute("aria-current", "page") : link.removeAttribute("aria-current");
  hideTip();
  if (camera) return loadCamera();
  document.title = document.querySelector("#walking h1").textContent;
  drawWalking();
}
addEventListener("hashchange", () => { open(); if (["#walking", "#camera"].includes(location.hash)) scrollTo(0, 0); });
addEventListener("DOMContentLoaded", open);
let width = innerWidth;
addEventListener("resize", () => { if (innerWidth !== width) { width = innerWidth; open(); } });
