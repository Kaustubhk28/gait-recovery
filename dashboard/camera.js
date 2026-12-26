"use strict";
// The camera part of the page. It uses the small helpers in app.js, and its data is only loaded when this part is opened.
const TESTS = {
  "squat": { title: "How close to normal is this squat?", reach: "Knee bend", verb: "bend their knees", joints: { left: [9, 10, 11], right: [13, 14, 15] }, both: true },
  "hurdle step": { title: "How close to normal is this hurdle step?", reach: "Hip bend of the lifted leg", verb: "lift the thigh", hip: true, joints: { left: [9, 10], right: [13, 14] } },
  "lunge": { title: "How close to normal is this lunge?", reach: "Knee bend of the front leg", verb: "bend the front knee", joints: { left: [9, 10, 11], right: [13, 14, 15] } },
};
const BONES = [[0, 1], [1, 2], [1, 3], [1, 6], [3, 4], [4, 5], [6, 7], [7, 8], [0, 9], [0, 13], [9, 10], [10, 11], [11, 12], [13, 14], [14, 15], [15, 16]];
const JOINTS = 17, FRAMES = 24, UNIT = 5, FRONT = 0, SIDE = 1;          // units of 5 mm
const film = { movement: "squat", leg: "left", person: null, moment: 0, turn: 0, facing: 0, playing: !matchMedia("(prefers-reduced-motion: reduce)").matches, timer: 0 };
const degrees = v => `${Math.round(v)}°`;
const test = () => TESTS[film.movement];
const everyone = () => CAMERA.people.filter(p => p.movement === film.movement && (test().both || p.leg === film.leg));
const normal = (movement, measure) => CAMERA.range.find(r => r[0] === movement && r[1] === measure).slice(2);          // people, low, middle, high, real change

// ---- the body
const joint = (person, moment, j) => person.motion.slice((moment * JOINTS + j) * 3, (moment * JOINTS + j) * 3 + 3);
const less = (a, b) => a.map((v, i) => v - b[i]);
function between(a, b) {
  const dot = a.reduce((sum, v, i) => sum + v * b[i], 0);
  return Math.acos(Math.max(-1, Math.min(1, dot / Math.hypot(...a) / Math.hypot(...b)))) * 180 / Math.PI;
}
function reachNow(person, moment) {
  const at = j => joint(person, moment, j), legs = test().both ? ["left", "right"] : [person.leg];
  const bend = legs.map(leg => {
    const [hip, knee, ankle] = test().joints[leg];
    return test().hip ? between(less(at(knee), at(hip)), less(at(0), at(1))) : 180 - between(less(at(hip), at(knee)), less(at(ankle), at(knee)));
  });
  return bend.reduce((a, b) => a + b) / bend.length;
}
function drawBody() {
  const p = film.person, W = Math.max(280, Math.round($("body").clientWidth)), H = Math.min(440, Math.round(W * .95)), scale = (H - 40) / 440;          // room for a tall person with arms up
  const angle = film.turn * Math.PI / 2, cos = Math.cos(angle), sin = Math.sin(angle);
  const spot = j => { const [x, y, z] = joint(p, film.moment, j); return [W / 2 + (x * cos + z * sin) * scale, H - 28 + y * scale]; };
  const spots = Array.from({ length: JOINTS }, (_, j) => spot(j));
  const used = new Set((test().both ? ["left", "right"] : [p.leg]).flatMap(leg => { const j = test().joints[leg]; return test().hip ? [`0-1`, `${j[0]}-${j[1]}`] : [`${j[0]}-${j[1]}`, `${j[1]}-${j[2]}`]; }));
  const now = reachNow(p, film.moment);
  $("body").replaceChildren(draw(W, H, `Person ${p.id} seen by the camera. ${test().reach} is ${degrees(now)} at this moment.`,
    el("line", { class: "floor", x1: W * .1, x2: W * .9, y1: H - 26, y2: H - 26 }),
    ...BONES.map(([a, b]) => el("line", { class: `bone${used.has(`${a}-${b}`) ? " measured" : ""}`, x1: spots[a][0], y1: spots[a][1], x2: spots[b][0], y2: spots[b][1] })),
    ...spots.map(([cx, cy], j) => el("circle", { class: "joint", cx, cy, r: (j === 2 ? 16 : 4) * Math.max(.8, scale) })),
    text(12, 26, test().reach), text(12, 58, degrees(now), { class: "big" })));
  $("moment").value = film.moment;
  $("moment").setAttribute("aria-valuetext", `${test().reach} ${degrees(now)}`);
}
function tick() {
  clearTimeout(film.timer);
  if ($("camera").hidden) return;
  const turning = Math.abs(film.facing - film.turn) > .01;
  if (turning) film.turn += (film.facing - film.turn) * .25; else film.turn = film.facing;
  if (film.playing) film.wait = (film.wait || 0) + 1;
  if (film.playing && film.wait >= 3) { film.wait = 0; film.moment = (film.moment + 1) % FRAMES; }
  if (film.playing || turning) { drawBody(); film.timer = setTimeout(tick, 40); } else drawBody();
}
function play(on) { film.playing = on; $("play").textContent = on ? "Pause" : "Play"; tick(); }

// ---- one person against everyone
function strip(measure, label) {
  const people = everyone(), [, low, , high] = normal(film.movement, measure), W = Math.max(300, Math.round($("ranges").clientWidth)), H = 132, base = 84;
  const values = people.map(p => p[measure][FRONT]).concat(low, high), step = measure === "lean" ? 10 : 20;
  const from = Math.max(0, Math.floor((Math.min(...values) - 2) / step) * step), to = Math.ceil((Math.max(...values) + 2) / step) * step;
  const x = v => 14 + (v - from) / (to - from) * (W - 28), placed = [];
  const dots = [...people].sort((a, b) => a[measure][FRONT] - b[measure][FRONT]).map(p => {
    const cx = x(p[measure][FRONT]);
    let lift = 0;
    while (placed.some(([px, pl]) => Math.abs(px - cx) < 9 && Math.abs(pl - lift) < 9)) lift += 3;
    placed.push([cx, lift]);
    return el("circle", { class: `someone${p === film.person ? " person" : ""}`, r: p === film.person ? 7 : 4.5, cx, cy: base - 6 - lift, onclick: () => choose(p),
      onpointermove: e => showTip(e, `Person ${p.id}`, `${label}: ${degrees(p[measure][FRONT])}`), onpointerleave: hideTip });
  });
  dots.sort((a, b) => a.classList.contains("person") - b.classList.contains("person"));
  const ticks = []; for (let v = from; v <= to; v += step) ticks.push(text(x(v), base + 20, degrees(v), { "text-anchor": "middle" }));
  return el("div", { class: "strip" }, el("h4", {}, label), draw(W, H - 18, `${label} of ${people.length} healthy people. Normal is ${degrees(low)} to ${degrees(high)}.`,
    el("rect", { class: "healthy", x: x(low), width: x(high) - x(low), y: 6, height: base - 6 }), el("line", { class: "axis", x1: 14, x2: W - 14, y1: base, y2: base }), ...ticks, ...dots));
}
function place(person, measure) {
  const [, low, , high] = normal(film.movement, measure).map(Math.round), v = Math.round(person[measure][FRONT]);          // as shown, so the words match the numbers
  return v < low ? "below normal" : v > high ? "above normal" : "normal";
}
function drawPerson() {
  const p = film.person, [, low, , high, change] = normal(film.movement, "reach"), lean = normal(film.movement, "lean");
  $("person").textContent = `Person ${p.id}`;
  $("against").querySelector("h3").textContent = `Against ${everyone().length} healthy people`;
  $("camera-result").replaceChildren(el("strong", {}, `${test().reach}: ${degrees(p.reach[FRONT])}, ${place(p, "reach")}.`),
    ` Normal is ${degrees(low)} to ${degrees(high)}. If this person tried again, the change would have to be more than ${degrees(change)} to be real.`);
  $("ranges").replaceChildren(strip("reach", test().reach), strip("lean", "Back lean"),
    el("p", { class: "note" }, `Back lean: ${degrees(p.lean[FRONT])}, ${place(p, "lean")}. Normal is ${degrees(lean[1])} to ${degrees(lean[3])}, and a real change is more than ${degrees(lean[4])}. Angles are averages of up to three tries, from the front camera.`));
  fillPeople();
}
function fillPeople() {
  if (!$("people-table").open) return;
  const heads = ["Person", test().reach, "From the side camera", "Back lean", "Result"];
  $("people-table").querySelector(".scroll").replaceChildren(el("table", {}, el("thead", {}, el("tr", {}, ...heads.map(h => el("th", { scope: "col" }, h)))),
    el("tbody", {}, ...everyone().map(p => el("tr", {}, el("td", {}, el("button", { type: "button", onclick: () => choose(p) }, String(p.id))),
      ...[degrees(p.reach[FRONT]), p.reach[SIDE] === null ? "Not seen" : degrees(p.reach[SIDE]), degrees(p.lean[FRONT]), place(p, "reach")].map(v => el("td", {}, v)))))));
}
function choose(person) {
  film.person = person; film.moment = 0; hideTip();
  drawPerson(); drawViews(); tick();
}
function step(by) { const list = everyone(); choose(list[(list.indexOf(film.person) + by + list.length) % list.length]); }

// ---- the experts
function drawExperts() {
  const rows = CAMERA.experts.filter(r => r[0] === film.movement), W = Math.max(280, Math.round($("experts").clientWidth)), H = 250, left = 34, base = H - 44;
  const all = rows.flatMap(r => r[2]), from = Math.floor(Math.min(...all) / 20) * 20, to = Math.ceil(Math.max(...all) / 20) * 20;
  const y = v => 10 + (to - v) / (to - from) * (base - 10), wide = (W - left) / rows.length, middle = v => v[Math.floor(v.length / 2)];
  const parts = [];
  for (let v = from; v <= to; v += 20) parts.push(el("line", { class: "grid", x1: left, x2: W, y1: y(v), y2: y(v) }), text(left - 6, y(v) + 4, degrees(v), { "text-anchor": "end" }));
  rows.forEach(([, score, values], i) => {
    const centre = left + wide * (i + .5), placed = [];
    for (const v of values) {
      let shift = 0;
      while (placed.some(([py, ps]) => Math.abs(py - y(v)) < 6 && Math.abs(ps - shift) < 6)) shift = shift > 0 ? -shift : 3 - shift;
      if (Math.abs(shift) > wide / 2 - 4) shift = 0;
      placed.push([y(v), shift]);
      parts.push(el("circle", { class: "someone plain", r: 3.5, cx: centre + shift, cy: y(v) }));
    }
    parts.push(el("line", { class: "middle", x1: centre - wide * .3, x2: centre + wide * .3, y1: y(middle(values)), y2: y(middle(values)) }),
      text(centre, base + 18, `Score ${score}: ${degrees(middle(values))}`, { "text-anchor": "middle", class: "strong" }), text(centre, base + 36, `${values.length} tries`, { "text-anchor": "middle" }));
  });
  $("experts").replaceChildren(draw(W, H, `${test().reach} of every try, grouped by the experts' score. The line marks the middle one.`, ...parts));
  const lowest = middle(rows[0][2]), highest = middle(rows[rows.length - 1][2]), tells = highest - lowest > normal(film.movement, "reach")[4];
  $("experts-title").textContent = tells ? "Experts like a deeper squat" : "Experts look at more than this angle";
  $("experts-words").textContent = tells
    ? `Three experts scored every try from 1 to 3. The best squats bent the knees about ${Math.round(highest - lowest)}° further than the lowest scored ones, but the groups overlap a lot.`
    : `Three experts scored every try from 1 to 3. Here the angle is about the same whatever the score, so they were judging something else.`;
  const [, tries, experts, model, right, common] = CAMERA.model.find(r => r[0] === film.movement), percent = v => `${Math.round(100 * v)}%`;
  $("model-words").textContent = `Could a model do the scoring? Not from this data. It was right for ${percent(right)} of ${tries} tries by people it had never seen, and always guessing the most common score is right for ${percent(common)}. `
    + `On a scale where 0 is guessing and 1 is perfect, the experts agree with each other at ${experts.toFixed(2)} and the model agrees with them at ${model.toFixed(2)}.`;
}

// ---- the results in short
function cameraResults() {
  const [people, low, , high, change] = normal("squat", "reach"), far = name => CAMERA.views.find(r => r[0] === name && r[1] === "reach").slice(2, 4);
  const [squats, squatsFar] = far("squat"), [lunges, lungesFar] = far("lunge"), [, , , , right, common] = CAMERA.model.find(r => r[0] === "squat");
  results("camera-results", [
    [`A normal squat bends the knees ${degrees(low)} to ${degrees(high)}`, `That is the middle 90% of ${people} healthy people. From one try to the next, a change of ${degrees(change)} or less could just be normal variation.`],
    ["Where the camera stands changes the answer", `Two cameras filmed the same movement. They disagreed by more than a real change for ${squatsFar} of ${squats} people doing squats and ${lungesFar} of ${lunges} legs doing lunges.`],
    ["A model couldn't replace the experts", `It scored ${share(right, 1)} of squats the way the experts did. Always guessing the most common score gets ${share(common, 1)}.`],
  ]);
}

// ---- the two cameras
function drawViews() {
  const people = CAMERA.people.filter(p => p.movement === film.movement && p.reach[SIDE] !== null), change = normal(film.movement, "reach")[4];
  const [, , pairs, far, , average] = CAMERA.views.find(r => r[0] === film.movement && r[1] === "reach");
  const W = Math.max(280, Math.round($("views").clientWidth)), H = Math.min(W, 400), left = 46, bottom = 48, all = people.flatMap(p => p.reach);
  const from = Math.floor(Math.min(...all) / 20) * 20, to = Math.ceil(Math.max(...all) / 20) * 20;
  const x = v => left + (v - from) / (to - from) * (W - left - 10), y = v => H - bottom - (v - from) / (to - from) * (H - bottom - 10), parts = [];
  const clip = v => Math.max(from, Math.min(to, v));
  const edge = by => [[Math.max(from, from - by), Math.max(from, from + by)], [Math.min(to, to - by), Math.min(to, to + by)]];
  const [[ax, ay], [bx, by]] = edge(change), [[cx, cy], [dx, dy]] = edge(-change);
  parts.push(el("path", { class: "healthy", d: `M${x(ax)} ${y(ay)}L${x(bx)} ${y(by)}L${x(to)} ${y(to)}L${x(dx)} ${y(dy)}L${x(cx)} ${y(cy)}L${x(from)} ${y(from)}Z` }));
  for (let v = from; v <= to; v += 20) parts.push(el("line", { class: "grid", x1: left, x2: W - 10, y1: y(v), y2: y(v) }), text(left - 6, y(v) + 4, degrees(v), { "text-anchor": "end" }), text(x(v), H - bottom + 18, degrees(v), { "text-anchor": "middle" }));
  parts.push(el("line", { class: "limit", x1: x(from), y1: y(from), x2: x(to), y2: y(to) }), text((left + W) / 2, H - 6, `${test().reach} from the front`, { "text-anchor": "middle" }), text(left + 6, 20, "From the side", {}));
  for (const p of people) parts.push(el("circle", { class: `someone${p === film.person ? " person" : ""}`, r: p === film.person ? 7 : 4.5, cx: x(p.reach[FRONT]), cy: y(clip(p.reach[SIDE])),
    onpointermove: e => showTip(e, `Person ${p.id}${test().both ? "" : `, ${p.leg} leg`}`, `Front camera: ${degrees(p.reach[FRONT])}`, `Side camera: ${degrees(p.reach[SIDE])}`), onpointerleave: hideTip }));
  $("views").replaceChildren(draw(W, H, "Each dot is a person, measured by both cameras at the same time. On the dashed line they agree.", ...parts));
  $("views-words").textContent = `Two cameras filmed the same movement at the same time. For ${far} of ${pairs} ${test().both ? "people" : "legs"} they differ by more than ${degrees(change)}, the size of a real change (outside the grey band).`
    + (Math.abs(average) >= 5 ? ` The front camera reads ${degrees(Math.abs(average))} ${average > 0 ? "more" : "less"} on average.` : "") + " So a person should always be filmed from the same place.";
}

function drawCamera() {
  const list = everyone(), same = film.person && list.find(p => p.id === film.person.id);
  // Open on someone in the middle of the range, and keep the same person when the movement changes.
  film.person = same || [...list].sort((a, b) => Math.abs(a.reach[FRONT] - normal(film.movement, "reach")[2]) - Math.abs(b.reach[FRONT] - normal(film.movement, "reach")[2]))[0];
  $("camera-checks").textContent = CAMERA.checks.map(([name, found]) => `${name}: ${number(found)}.`).join(" ");
  $("which-leg").hidden = Boolean(test().both);
  document.querySelector("#camera h1").textContent = document.title = test().title;
  $("moment").max = FRAMES - 1;
  cameraResults(); drawPerson(); drawExperts(); drawViews(); play(film.playing);
}
for (const input of document.querySelectorAll("[name=movement]")) input.addEventListener("change", () => { film.movement = input.value; film.moment = 0; drawCamera(); });
$("leg").addEventListener("change", event => { film.leg = event.target.value; film.moment = 0; film.person = everyone().find(p => p.id === film.person.id) || film.person; drawCamera(); });
$("person-before").addEventListener("click", () => step(-1));
$("person-after").addEventListener("click", () => step(1));
$("play").addEventListener("click", () => play(!film.playing));
$("moment").addEventListener("input", event => { film.moment = Number(event.target.value); film.playing ? play(false) : drawBody(); });
$("turn").addEventListener("click", () => { film.facing = 1 - film.facing; $("turn").textContent = film.facing ? "See from the front" : "See from the side"; tick(); });
$("people-table").addEventListener("toggle", () => fillPeople());
