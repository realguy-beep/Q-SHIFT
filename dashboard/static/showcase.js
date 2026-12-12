"use strict";

const ARMS = ["standard", "tuned", "bposd"];
const Q_LABEL = { 0: "None", 0.01: "Light", 0.02: "Strong" };
let INFO = null;
let polling = null;

const $ = (id) => document.getElementById(id);
const fmtInt = (n) => n.toLocaleString("en-US");
const pct = (x, d = 2) => `${(100 * x).toFixed(d)}%`;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function drawBars(box, arms, labels) {
  box.replaceChildren();
  const top = Math.max(...ARMS.map((a) => arms[a].ci[1]), 1e-9);
  for (const a of ARMS) {
    const v = arms[a];
    const row = el("div", "bar-row");
    row.append(el("div", "bar-label", labels[a]));
    const track = el("div", "bar-track");
    const fill = el("div", `bar-fill ${a}`);
    fill.style.width = `${(100 * v.rate) / top}%`;
    const ci = el("div", "bar-ci");
    ci.style.left = `${(100 * v.ci[0]) / top}%`;
    ci.style.width = `${(100 * (v.ci[1] - v.ci[0])) / top}%`;
    ci.title = `95% interval ${pct(v.ci[0])} to ${pct(v.ci[1])}`;
    const value = el("span", "bar-value", `${fmtInt(v.errors)} errors · ${pct(v.rate)}`);
    if (v.rate / top < 0.45) {
      value.classList.add("outside");
      value.style.left = `calc(${(100 * v.ci[1]) / top}% + 10px)`;
    }
    track.append(fill, ci, value);
    row.append(track);
    box.append(row);
  }
}

function renderPublished() {
  const preset = $("preset").value;
  const q = Number($("q").value);
  const pub = INFO.published[preset];
  const row = pub.by_q.find((r) => r.q === q);
  $("pub-headline").replaceChildren(
    "Under bursts, BP+OSD made ",
    el("b", "", `${(100 * pub.reduction_vs_tuned).toFixed(1)}% fewer`),
    ` logical errors than tuned PyMatching (95% CI ${(100 * pub.reduction_ci[0]).toFixed(1)} to ${(100 * pub.reduction_ci[1]).toFixed(1)}%).`
  );
  drawBars($("pub-bars"), row.arms, INFO.arms);
  const t = $("pub-table");
  t.replaceChildren();
  const head = el("tr");
  head.append(el("th", "", "Decoder"), ...INFO.qs.map((x) => el("th", "", `${Q_LABEL[x]} bursts`)));
  t.append(head);
  for (const a of ARMS) {
    const tr = el("tr");
    tr.append(el("td", "", INFO.arms[a]), ...pub.by_q.map((r) => el("td", "", fmtInt(r.arms[a].errors))));
    t.append(tr);
  }
  $("pub-note").textContent =
    `${pub.label}. Logical errors out of ${fmtInt(row.shots)} shots per burst strength; bars show the selected ` +
    `strength with 95% intervals. The headline is the pre-registered average over light and strong bursts. ` +
    `Source: ${pub.source}.`;
}

function renderLive(r) {
  $("live-empty").hidden = true;
  $("live").hidden = false;
  const tk = r.arms.tuned.errors;
  const bk = r.arms.bposd.errors;
  const head = $("live-headline");
  if (tk < 10) {
    // A percentage from a handful of errors is noise; say so instead of printing it.
    head.textContent =
      `On these ${fmtInt(r.shots)} shots: BP+OSD ${fmtInt(bk)} error${bk === 1 ? "" : "s"}, tuned PyMatching ${fmtInt(tk)}. ` +
      "Too few errors to compare fairly; run 10,000 or 20,000 shots.";
  } else if (bk < tk) {
    head.replaceChildren(
      `On these ${fmtInt(r.shots)} shots, BP+OSD made `,
      el("b", "", `${(100 * (1 - bk / tk)).toFixed(0)}% fewer`),
      ` logical errors than tuned PyMatching (${fmtInt(bk)} vs ${fmtInt(tk)}).`
    );
  } else {
    head.textContent =
      `On these ${fmtInt(r.shots)} shots, BP+OSD did not beat tuned PyMatching (${fmtInt(bk)} vs ${fmtInt(tk)}). ` +
      "Small runs vary; the published study is the reliable comparison.";
  }
  drawBars($("live-bars"), r.arms, INFO.arms);
  $("live-note").textContent =
    `${r.preset_label}, ${Q_LABEL[r.q].toLowerCase()} bursts. Shots where only one of the two failed: ` +
    `BP+OSD alone ${r.discordant.bposd_only}, tuned PyMatching alone ${r.discordant.tuned_only}. ` +
    `Demo seed ${r.seed}. Not research evidence.`;
}

function renderTally(tally) {
  const t = $("tally");
  $("tally-empty").hidden = tally.length > 0;
  $("tally-section").hidden = tally.length === 0;
  t.hidden = tally.length === 0;
  t.replaceChildren();
  if (!tally.length) return;
  const head = el("tr");
  head.append(...["Setting", "Bursts", "Runs", "Shots", "Standard", "Tuned", "BP+OSD", "BP+OSD vs tuned"]
    .map((h) => el("th", "", h)));
  t.append(head);
  for (const x of tally) {
    const tr = el("tr");
    const tk = x.errors.tuned, bk = x.errors.bposd;
    const red = tk < 10 ? "too few errors"
      : bk <= tk ? `${(100 * (1 - bk / tk)).toFixed(0)}% fewer` : `${(100 * (bk / tk - 1)).toFixed(0)}% more`;
    tr.append(el("td", "", INFO.presets[x.preset].label), el("td", "", Q_LABEL[x.q]), el("td", "", String(x.runs)),
      el("td", "", fmtInt(x.shots)), ...ARMS.map((a) => el("td", "", fmtInt(x.errors[a]))), el("td", "", red));
    t.append(tr);
  }
}

function setRunning(on, text, frac) {
  $("run").disabled = on;
  $("progress").hidden = !on;
  if (on) {
    $("progress-text").textContent = text;
    $("progress-fill").style.width = `${Math.round(100 * frac)}%`;
  }
}

let pollFailures = 0;
let pollBusy = false;

async function poll() {
  if (pollBusy) return; // a slow reply must not stack up overlapping polls
  pollBusy = true;
  let s;
  try {
    const res = await fetch("/api/showcase/status", { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    s = await res.json();
    pollFailures = 0;
  } catch (e) {
    pollFailures += 1;
    if (pollFailures >= 10) {
      clearInterval(polling);
      polling = null;
      setRunning(false);
      alert("Lost contact with the local server. Check its window, then reload this page.");
    }
    return;
  } finally {
    pollBusy = false;
  }
  renderTally(s.tally);
  const job = s.job;
  if (!job) return;
  if (job.state === "running") {
    setRunning(true, `${job.stage[0].toUpperCase()}${job.stage.slice(1)}…`, Math.max(0.05, job.fraction));
    return;
  }
  clearInterval(polling);
  polling = null;
  setRunning(false);
  if (job.state === "done") renderLive(job.result);
  else alert(`The demo run failed: ${job.error}`);
}

async function run() {
  const body = { preset: $("preset").value, q: Number($("q").value), shots: Number($("shots").value) };
  let res;
  try {
    res = await fetch("/api/showcase/run", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch (e) {
    alert("The local server is not reachable. Start it, then reload this page.");
    return;
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    alert(err.detail || "The demo run could not start.");
    return;
  }
  setRunning(true, "Starting…", 0.02);
  pollFailures = 0;
  if (!polling) polling = setInterval(poll, 700);
}

async function init() {
  try {
    INFO = await (await fetch("/api/showcase", { cache: "no-store" })).json();
  } catch (e) {
    $("live-empty").textContent = "The local server is not reachable. Start it, then reload this page.";
    return;
  }
  for (const [k, v] of Object.entries(INFO.presets)) {
    const o = el("option", "", v.label);
    o.value = k;
    $("preset").append(o);
  }
  $("preset").addEventListener("change", renderPublished);
  $("q").addEventListener("change", renderPublished);
  $("run").addEventListener("click", run);
  renderPublished();
  renderTally(INFO.tally);
  if (INFO.job && INFO.job.state === "running") polling = setInterval(poll, 700);
  else if (INFO.job && INFO.job.state === "done") renderLive(INFO.job.result);
}

init();
