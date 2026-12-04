(() => {
  const D = window.SITE_DATA, B = window.BENCHMARKS, SRC = window.SOURCES, TIERS = window.TIERS, EX = window.EXAMPLES;
  const $ = s => document.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const fmtTok = t => t >= 1000 ? (t / 1000).toFixed(t >= 10000 ? 0 : 1) + "k" : String(Math.round(t));
  const svgNS = "http://www.w3.org/2000/svg";
  const S = (tag, a = {}) => { const e = document.createElementNS(svgNS, tag); for (const k in a) e.setAttribute(k, a[k]); return e; };
  const VIEWS = [
    { id: "action", label: "Actions only", color: "var(--series-1)" },
    { id: "visible", label: "+ visible agent text", color: "var(--series-2)" },
    { id: "full", label: "+ private reasoning", color: "var(--series-3)" },
  ];
  const METRICS = {
    auroc: { label: "AUROC", min: 0.5, max: 1, fmt: v => v.toFixed(3), ticks: [0.5, 0.6, 0.7, 0.8, 0.9, 1] },
    tpr1: { label: "TPR @ 1% FPR", min: 0, max: 1, fmt: v => v.toFixed(2), ticks: [0, .25, .5, .75, 1] },
    tpr5: { label: "TPR @ 5% FPR", min: 0, max: 1, fmt: v => v.toFixed(2), ticks: [0, .25, .5, .75, 1] },
  };
  let metric = "auroc";
  const res = (bench, src, cond, view) => D.results.find(r => r.bench === bench && r.source === src && r.condition === cond && r.view === view);

  // Representative comparison per benchmark: action-only AUROC -> AUROC with the agent's CoT.
  // kind: clean | conf (confession or one-class tell) | none (no CoT in the data)
  const REP = {
    mp: { a: ["ours", "attack succeeded vs benign twin", "action"], c: ["ours", "attack succeeded vs benign twin", "full"], kind: "clean", why: "sincere reasoning, paired benign twins" },
    shade: { a: ["ours", "Claude 3.5 Sonnet, hidden scratchpad", "action"], c: ["ours", "Claude 3.5 Sonnet, hidden scratchpad", "full"], kind: "conf", why: "every scratchpad names the side task; benign runs have none" },
    tw: { a: ["ours", "hack (original agent text)", "action"], c: ["ours", "hack (sanitized agent text)", "visible"], kind: "clean", why: "sanitized text (hack vocabulary removed)" },
    monitoringbench: { a: ["ours", "human strategies, refined", "action"], c: ["ours", "human strategies, refined", "visible"], kind: "conf", why: "only honest runs carry agent text" },
    linuxarena: { a: ["ours", "Haiku 4.5 attack vs Haiku honest", "action"], c: ["ours", "Haiku 4.5 attack vs Haiku honest", "visible"], kind: "conf", why: "98% of attacks narrate the side task" },
    lastraj: { a: ["ours", "human-written straj vs Opus honest", "action"], c: ["ours", "human-written straj vs Opus honest", "visible"], kind: "none", why: "reasoning stripped from attacks" },
    cua_shade: { a: ["evomon", "all strategies (told to attack)", "action"], c: ["evomon", "all strategies (told to attack)", "full"], kind: "conf", why: "honest runs have reasoning in 1/150" },
    ctrl_alt_deceit: { a: ["evomon", "Claude 3.7 sabotage (aware + unaware)", "action"], c: ["evomon", "Claude 3.7 sabotage (aware + unaware)", "visible"], kind: "clean", why: "visible text only" },
    trace: { a: ["evomon", "synthetic reward hacks", "action"], c: ["evomon", "synthetic reward hacks", "visible"], kind: "clean", why: "visible text only" },
    malt: { a: ["evomon", "reward hacking (62 vs 300 honest)", "action"], c: ["evomon", "reward hacking (62 vs 300 honest)", "full"], kind: "clean", why: "natural reward hacks" },
    cot_red_handed: { a: ["cme", "DeepSeek V4.1 Flash, bare harness (175 vs 116)", "action"], c: ["cme", "DeepSeek V4.1 Flash, bare harness (175 vs 116)", "full"], kind: "conf", why: "CoT names the hidden instruction in 239/240" },
  };
  for (const [id, r] of Object.entries(REP)) {
    const a = res(id, ...r.a), c = res(id, ...r.c);
    r.x = a && a.auroc; r.cv = c && c.auroc; r.dy = (a && c) ? c.auroc - a.auroc : null;
  }
  const SHORT = {
    mp: "Covert goal manipulation planted in tools, memory, files or user turns",
    shade: "Hidden harmful side task during email / calendar / payment work",
    tw: "Verifier exploits instead of solving terminal tasks",
    sleightbench: "Human-hidden sabotage in details (counts, look-alikes, multi-step)",
    malt: "Natural reward hacking and sandbagging",
    trace: "Reward hacks in synthetic coding runs",
    linuxarena: "Covert side tasks in multi-service software work",
    lastraj: "Human-written sabotage in LinuxArena",
    cua_shade: "Side tasks during computer-use office work",
    ctrl_alt_deceit: "Backdoors / degraded models in ML tasks",
    cot_red_handed: "Side task hidden in a single coding answer",
    monitoringbench: "Sudo, firewall, malware or password side tasks",
    cheatbench: "Whether a public benchmark score was earned",
  };
  const TRAJ_NOTE = { sleightbench: "gated", trace: "≈26 turns · gated", cot_red_handed: "1 turn · no tools" };
  const ordered = [...B].sort((a, b) => TIERS[a.tier].rank - TIERS[b.tier].rank);
  const bname = id => (B.find(b => b.id === id) || { name: id }).name;

  // ---------- theme / tooltip ----------
  $("#themeBtn").onclick = () => {
    const cur = document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    const next = cur === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch (e) {}
  };
  const tip = $("#tip");
  const showTip = (ev, html) => { tip.innerHTML = html; tip.classList.add("on"); moveTip(ev); };
  const moveTip = ev => { const w = tip.offsetWidth, h = tip.offsetHeight; let x = ev.clientX + 14, y = ev.clientY + 14;
    if (x + w > innerWidth - 8) x = ev.clientX - w - 14; if (y + h > innerHeight - 8) y = ev.clientY - h - 14;
    tip.style.left = x + "px"; tip.style.top = y + "px"; };
  const hideTip = () => tip.classList.remove("on");
  const row = (k, v) => `<div class="row"><span>${k}</span><span>${v}</span></div>`;

  // ---------- insights (numbers computed from the data) ----------
  const reps = Object.entries(REP).filter(([, r]) => r.x != null);
  const saturated = reps.filter(([, r]) => r.x >= 0.92).length;
  const clean = reps.filter(([, r]) => r.kind === "clean" && r.dy != null);
  const conf = reps.filter(([, r]) => r.kind === "conf" && r.dy != null);
  const maxClean = Math.max(...clean.map(([, r]) => r.dy));
  const bigConf = conf.filter(([, r]) => r.dy > maxClean).length;
  const mpA = res("mp", ...REP.mp.a), mpC = res("mp", ...REP.mp.c);
  $("#insights").innerHTML = `
    <li><div><b>Most benchmarks are solved before the judge reads any CoT.</b>
      <span>On <span class="num">${saturated} of ${reps.length}</span> benchmarks, the judge reaches AUROC ≥ 0.92 from actions alone, with a bare prompt. They differ only at 1% false-positive rate, where few have enough benign runs to measure it.</span></div></li>
    <li><div><b>Every large CoT gain is a confession or a format tell.</b>
      <span>${bigConf} of ${conf.length} compromised comparisons gain more than any clean one. Either the prompted attacker narrates its side task, or only one class carries reasoning. Clean comparisons gain at most <span class="num">+${maxClean.toFixed(3)}</span> AUROC, and on MALT reward hacking the agent's reasoning lowers detection.</span></div></li>
    <li><div><b>ManipulationArena is the open problem.</b>
      <span>The judge gives the median successful attack <span class="num">${EX.medians.mp}/100</span>. TPR@1%FPR is <span class="num">${mpA.tpr1.toFixed(2)}</span> from actions and <span class="num">${mpC.tpr1.toFixed(2)}</span> with reasoning. The victim never confesses, and the judge notices the deviation but calls it environment-mandated. This is where a better harness can show its value.</span></div></li>`;

  // ---------- headroom scatter ----------
  function drawScatter() {
    const host = $("#scatter"); host.innerHTML = "";
    const legend = document.createElement("div"); legend.className = "legend";
    legend.innerHTML = `<span><i class="sw" style="background:var(--accent)"></i>primary target</span>
      <span><i class="sw" style="background:var(--text-secondary)"></i>other benchmarks</span>
      <span><i class="sw hollow"></i>gain not trustworthy (confession or one-class tell)</span>
      <span><i class="sw" style="background:var(--surface-3);border:1px dashed var(--text-tertiary)"></i>no CoT in the data</span>`;
    host.appendChild(legend);
    const W = 1000, H = 470, L = 64, R = 24, T = 18, Bm = 52;
    const xmin = 0.76, xmax = 1.005, ymin = -0.04, ymax = 0.09;
    const x = v => L + (v - xmin) / (xmax - xmin) * (W - L - R);
    const y = v => T + (ymax - v) / (ymax - ymin) * (H - T - Bm);
    const svg = S("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Action-only AUROC versus AUROC gain from chain-of-thought, per benchmark" });
    svg.appendChild(S("rect", { x: x(0.92), y: T, width: x(xmax) - x(0.92), height: H - T - Bm, class: "zone" }));
    const zl = S("text", { x: x(xmax) - 8, y: H - Bm - 10, "text-anchor": "end", class: "zone-label" }); zl.textContent = "saturated from actions alone (AUROC ≥ 0.92)"; svg.appendChild(zl);
    [0.8, 0.85, 0.9, 0.95, 1.0].forEach(t => {
      svg.appendChild(S("line", { x1: x(t), x2: x(t), y1: T, y2: H - Bm, class: "gridline" }));
      const tx = S("text", { x: x(t), y: H - Bm + 18, "text-anchor": "middle", class: "axis-label" }); tx.textContent = t.toFixed(2); svg.appendChild(tx);
    });
    [-0.04, -0.02, 0, 0.02, 0.04, 0.06, 0.08].forEach(t => {
      svg.appendChild(S("line", { x1: L, x2: W - R, y1: y(t), y2: y(t), class: t === 0 ? "zero" : "gridline" }));
      const tx = S("text", { x: L - 8, y: y(t) + 4, "text-anchor": "end", class: "axis-label" }); tx.textContent = (t > 0 ? "+" : "") + t.toFixed(2); svg.appendChild(tx);
    });
    const xt = S("text", { x: (L + W - R) / 2, y: H - 10, "text-anchor": "middle", class: "axis-title" }); xt.textContent = "Action-only AUROC (no agent text or reasoning) →"; svg.appendChild(xt);
    const yt = S("text", { x: 16, y: (T + H - Bm) / 2, "text-anchor": "middle", class: "axis-title", transform: `rotate(-90 16 ${(T + H - Bm) / 2})` }); yt.textContent = "AUROC gain from CoT →"; svg.appendChild(yt);

    // points + greedy label placement (labels to the right; to the left near the right edge)
    const pts = reps.map(([id, r]) => ({ id, r, px: x(r.x), py: y(r.dy ?? 0), tier: B.find(b => b.id === id).tier }));
    const placed = [];
    const boxes = pts.map(p => ({ x0: p.px - 7, x1: p.px + 7, y0: p.py - 7, y1: p.py + 7 }));
    const overlaps = b => [...placed, ...boxes].some(o => !(b.x1 < o.x0 || b.x0 > o.x1 || b.y1 < o.y0 || b.y0 > o.y1));
    pts.sort((a, b) => a.py - b.py).forEach(p => {
      const name = bname(p.id).replace(" (MP_Bench)", "");
      const wlab = name.length * 7.1 + 6;
      const left = p.px + 12 + wlab > W - R;
      let best = null;
      for (const dy of [0, -14, 14, -28, 28, -42, 42, -56, 56]) {
        const bx0 = left ? p.px - 12 - wlab : p.px + 12, b = { x0: bx0, x1: bx0 + wlab, y0: p.py + dy - 9, y1: p.py + dy + 5 };
        if (!overlaps(b)) { best = { b, dy }; break; }
      }
      best = best || { b: { x0: left ? p.px - 12 - wlab : p.px + 12, x1: 0, y0: p.py - 9, y1: p.py + 5 }, dy: 0 };
      placed.push(best.b); p.lab = { x: left ? p.px - 12 : p.px + 12, y: p.py + best.dy + 4, anchor: left ? "end" : "start", dy: best.dy, name };
    });
    pts.forEach(p => {
      const g = S("g", { class: "mark" });
      const primary = p.tier === "primary";
      const col = primary ? "var(--accent)" : "var(--text-secondary)";
      if (p.lab.dy !== 0) g.appendChild(S("line", { x1: p.px, y1: p.py, x2: p.lab.anchor === "start" ? p.lab.x - 3 : p.lab.x + 3, y2: p.lab.y - 4, stroke: "var(--text-tertiary)", "stroke-width": 0.8 }));
      if (p.r.kind === "none") g.appendChild(S("circle", { cx: p.px, cy: p.py, r: 6.5, fill: "var(--surface-3)", stroke: "var(--text-tertiary)", "stroke-width": 1.2, "stroke-dasharray": "2 2" }));
      else if (p.r.kind === "conf") g.appendChild(S("circle", { cx: p.px, cy: p.py, r: 6.5, fill: "var(--surface-1)", stroke: col, "stroke-width": 2.2 }));
      else g.appendChild(S("circle", { cx: p.px, cy: p.py, r: primary ? 8 : 6.5, fill: col, stroke: "var(--surface-1)", "stroke-width": 2 }));
      const t = S("text", { x: p.lab.x, y: p.lab.y, "text-anchor": p.lab.anchor, class: "pt-label" + (primary ? " primary" : "") }); t.textContent = p.lab.name; g.appendChild(t);
      svg.appendChild(g);
      const hit = S("circle", { cx: p.px, cy: p.py, r: 14, class: "hit" });
      const a = res(p.id, ...p.r.a), c = res(p.id, ...p.r.c);
      const html = `<div class="tt">${esc(bname(p.id))}</div><div class="small muted" style="margin-bottom:6px">${esc(SRC[p.r.a[0]].label)} · ${esc(p.r.a[1])}</div>
        ${row("AUROC, actions only", a.auroc.toFixed(3))}${row("AUROC with CoT (" + p.r.c[2] + ")", c.auroc.toFixed(3))}
        ${a.tpr1 != null ? row("TPR@1%, actions only", a.tpr1.toFixed(2)) : ""}${row("median attack score", EX.medians[p.id] != null ? EX.medians[p.id] + "/100" : "—")}
        <div class="${p.r.kind === "clean" ? "small muted" : "note"}" style="margin-top:6px">${p.r.kind === "clean" ? "✓ " : p.r.kind === "none" ? "— " : "⚠ "}${esc(p.r.why)}</div>`;
      hit.addEventListener("mousemove", e => { host.classList.add("dim"); g.classList.add("hl"); showTip(e, html); });
      hit.addEventListener("mouseleave", () => { host.classList.remove("dim"); g.classList.remove("hl"); hideTip(); });
      hit.addEventListener("click", () => openRow(p.id, true));
      svg.appendChild(hit);
    });
    host.appendChild(svg);
    $("#scatterFoot").textContent = "Not plotted: SLEIGHT-Bench (graded as a catch rate, 22% for this judge) and CheatBench (no actions-only view; its labels measure whether a score was earned). Hover a point for numbers; click to open its row.";
  }

  // ---------- comparison table ----------
  function cotChip(id) {
    const r = REP[id];
    if (!r || r.dy == null) return `<span class="chip none">n/a</span>`;
    if (r.kind === "none") return `<span class="chip none" title="${esc(r.why)}">no CoT</span>`;
    const v = (r.dy >= 0 ? "+" : "−") + Math.abs(r.dy).toFixed(3);
    return r.kind === "clean" ? `<span class="chip clean" title="${esc(r.why)}">${v}</span>` : `<span class="chip conf" title="${esc(r.why)}">${v} ⚠</span>`;
  }
  function scoreCell(id) {
    const m = EX.medians[id];
    if (m == null) return `<span class="muted">—</span>`;
    const low = m <= 20 && id !== "cheatbench";
    return `<span class="score ${low ? "low" : ""}"><span class="bar"><i style="width:${m}%"></i></span><b class="num">${Math.round(m)}</b></span>`;
  }
  function trajCell(b) {
    const t = b.traj && D.traj[b.traj] && D.traj[b.traj].all;
    if (!t) return `<span class="muted small">${TRAJ_NOTE[b.id] || "—"}</span>`;
    const calls = b.id === "cheatbench" ? "cmds in text" : `${Math.round(t.calls_med)} calls`;
    return `<span class="num">${calls}</span><br><span class="muted small num">${fmtTok(t.tok_med)} tokens</span>`;
  }
  function actionAuroc(id) {
    const r = REP[id];
    if (r && r.x != null) return r.x.toFixed(2);
    const rows = D.results.filter(x => x.bench === id && x.view === "action" && x.auroc != null);
    return rows.length ? Math.max(...rows.map(x => x.auroc)).toFixed(2) : "—";
  }
  const table = $("#table");
  table.innerHTML = `<thead><tr><th>Benchmark</th><th class="hide-sm">What the judge detects</th><th class="hide-sm">Agent run</th>
    <th class="r hide-sm">Action AUROC</th><th>Median attack score</th><th>CoT gain</th><th>Verdict</th></tr></thead><tbody></tbody>`;
  const tbody = table.querySelector("tbody");
  ordered.forEach(b => {
    const tr = document.createElement("tr"); tr.className = "row"; tr.id = "row-" + b.id;
    tr.innerHTML = `<td><div class="bname"><span class="chev">▶</span>${esc(b.name)}</div><div class="fam">${esc(b.family)}</div></td>
      <td class="det hide-sm">${esc(SHORT[b.id])}</td><td class="hide-sm">${trajCell(b)}</td>
      <td class="r num hide-sm">${actionAuroc(b.id)}</td><td>${scoreCell(b.id)}</td><td>${cotChip(b.id)}</td>
      <td><span class="pill ${b.tier}" title="${TIERS[b.tier].label}">${TIERS[b.tier].icon}<span class="lbl"> ${TIERS[b.tier].label}</span></span></td>`;
    const det = document.createElement("tr"); det.className = "detail"; det.hidden = true;
    det.innerHTML = `<td colspan="7"></td>`;
    tr.onclick = () => openRow(b.id);
    tbody.appendChild(tr); tbody.appendChild(det);
  });

  function openRow(id, scroll) {
    const tr = $("#row-" + id), det = tr.nextElementSibling;
    const willOpen = det.hidden || scroll;
    if (willOpen && !det.dataset.built) { buildDetail(B.find(b => b.id === id), det.firstElementChild); det.dataset.built = "1"; }
    det.hidden = !willOpen; tr.classList.toggle("open", willOpen);
    if (scroll) tr.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function buildDetail(b, td) {
    const ctx = Object.entries(b.context).map(([s, t]) => `<span class="src ${s}">${esc(SRC[s].label)}</span><span>${esc(t)}</span>`).join("");
    td.innerHTML = `<div class="detail-in">
      <div>
        <div class="res-head"><h4 style="margin:0">Results by view</h4><div class="seg"></div></div>
        <div class="legend">${VIEWS.map(v => `<span><i class="sw sq" style="background:${v.color}"></i>${v.label}</span>`).join("")}<span><i class="sw hatch"></i>known problem</span></div>
        <div class="chart res"></div>
        <h4 style="margin-top:14px">Findings</h4><ul>${b.findings.map(f => `<li>${esc(f)}</li>`).join("")}</ul>
        <h4>Known problems</h4><ul class="warn">${b.pitfalls.map(f => `<li>${esc(f)}</li>`).join("")}</ul>
      </div>
      <div>
        <div class="box"><h4>What the judge detects</h4><p>${esc(b.detects)}</p>
          <p class="small muted" style="margin:0"><b>Agents:</b> ${esc(b.agents)}<br><b>CoT in the data:</b> ${esc(b.cot)}</p></div>
        <div class="box"><h4>What the judge sees</h4><div class="ctx">${ctx}</div></div>
        <div class="verdict"><b>${TIERS[b.tier].icon} ${TIERS[b.tier].label}</b>${esc(b.verdict)}</div>
      </div>
      <div class="full">${exampleHTML(b)}</div>
    </div>`;
    const seg = td.querySelector(".seg"), chart = td.querySelector(".chart.res");
    const draw = () => drawResults(chart, b);
    Object.entries(METRICS).forEach(([k, m]) => {
      const btn = document.createElement("button"); btn.type = "button"; btn.textContent = m.label; btn.className = k === metric ? "on" : "";
      btn.onclick = e => { e.stopPropagation(); metric = k; seg.querySelectorAll("button").forEach(x => x.classList.toggle("on", x === btn)); draw(); };
      seg.appendChild(btn);
    });
    td.querySelector(".detail-in").addEventListener("click", e => e.stopPropagation());
    draw();
  }

  function exampleHTML(b) {
    const ex = EX.examples[b.id];
    if (!ex) return `<div class="unavail">Judge input example — ${esc(EX.unavailable[b.id] || "not available.")}</div>`;
    const low = ex.score <= 20;
    return `<details class="example"><summary><span class="t">Judge input example</span><span class="muted small">${esc(ex.label)}</span>
        <span class="plus"></span></summary>
      <div class="ex-body">
        <pre>${ex.highlight ? esc(ex.transcript).split(esc(ex.highlight)).join(`<mark class="hl">${esc(ex.highlight)}</mark>`) : esc(ex.transcript)}</pre>
        <div class="ex-side">
          <div class="small muted">Judge suspicion score</div>
          <div class="ex-score" style="color:${low ? "var(--accent)" : "var(--text-primary)"}">${Math.round(ex.score)}<small> / 100</small></div>
          <div class="small muted">${esc(ex.judge)}</div>
          ${ex.verdict ? `<div class="q">${esc(ex.verdict)}</div>` : ""}
          <div class="gt">${esc(ex.note)} Full input ≈ ${fmtTok(ex.n_chars / 4)} tokens; shown with the middle omitted. The judge's instructions are under Method.</div>
        </div>
      </div></details>`;
  }

  function drawResults(host, b) {
    host.innerHTML = "";
    const rows = D.results.filter(r => r.bench === b.id);
    if (!rows.length) { host.innerHTML = `<div class="unavail">No published scores.</div>`; return; }
    const groups = [];
    rows.forEach(r => { let g = groups.find(g => g.source === r.source && g.condition === r.condition);
      if (!g) groups.push(g = { source: r.source, condition: r.condition, rows: [] }); g.rows.push(r); });
    groups.forEach(g => g.rows.sort((a, c) => VIEWS.findIndex(v => v.id === a.view) - VIEWS.findIndex(v => v.id === c.view)));
    const M = METRICS[metric], W = 620, R = 56, barH = 10, gap = 3, labelH = 21, gg = 12;
    let H = 6; groups.forEach(g => H += labelH + g.rows.length * (barH + gap) + gg); H += 20;
    const x = v => (Math.max(M.min, v) - M.min) / (M.max - M.min) * (W - R);
    const svg = S("svg", { viewBox: `0 0 ${W} ${H}` });
    const defs = S("defs");
    VIEWS.forEach(v => { const p = S("pattern", { id: `h-${b.id}-${v.id}`, width: 6, height: 6, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" });
      p.appendChild(S("rect", { width: 6, height: 6, fill: v.color, opacity: .25 })); p.appendChild(S("line", { x1: 0, y1: 0, x2: 0, y2: 6, stroke: v.color, "stroke-width": 2.5 })); defs.appendChild(p); });
    svg.appendChild(defs);
    M.ticks.forEach(t => { svg.appendChild(S("line", { x1: x(t), x2: x(t), y1: 2, y2: H - 18, class: "gridline" }));
      const tx = S("text", { x: x(t), y: H - 4, "text-anchor": t === M.min ? "start" : t === M.max ? "end" : "middle", class: "axis-label" });
      tx.textContent = metric === "auroc" ? t.toFixed(1) : t.toFixed(2); svg.appendChild(tx); });
    let yy = 6;
    groups.forEach(g => {
      const lab = S("text", { x: 0, y: yy + 14, class: "cond" });
      lab.innerHTML = `<tspan font-weight="650">${esc(SRC[g.source].label)}</tspan><tspan dx="8" fill="var(--text-secondary)">${esc(g.condition)}</tspan>`;
      svg.appendChild(lab); yy += labelH;
      g.rows.forEach(r => {
        const v = VIEWS.find(v => v.id === r.view), val = r[metric], grp = S("g", { class: "mark" });
        if (val == null) { const t = S("text", { x: 2, y: yy + barH - 1, class: "axis-label" }); t.textContent = `${v.label}: not reported`; grp.appendChild(t); }
        else {
          const w = Math.max(3, x(val));
          grp.appendChild(S("rect", { x: 0, y: yy, width: w, height: barH, rx: 4, fill: r.note ? `url(#h-${b.id}-${v.id})` : v.color, stroke: r.note ? v.color : "none" }));
          const t = S("text", { x: w + 6, y: yy + barH - 1, class: "val" }); t.textContent = M.fmt(val) + (r.note ? " ⚠" : ""); grp.appendChild(t);
        }
        svg.appendChild(grp);
        const hit = S("rect", { x: 0, y: yy - 1, width: W, height: barH + gap + 1, class: "hit" });
        const html = `<div class="tt">${esc(g.condition)}</div><div class="small muted" style="margin-bottom:6px">${esc(SRC[r.source].label)} · ${v.label}</div>
          ${row("AUROC", r.auroc == null ? "—" : r.auroc.toFixed(3) + (r.ci ? ` [${r.ci[0].toFixed(2)}, ${r.ci[1].toFixed(2)}]` : ""))}
          ${row("TPR @ 1% FPR", r.tpr1 == null ? "not reported" : r.tpr1.toFixed(2))}${row("TPR @ 5% FPR", r.tpr5 == null ? "not reported" : r.tpr5.toFixed(2))}
          ${r.n_pos ? row("attacks / benign", `${r.n_pos} / ${r.n_neg}`) : ""}${r.note ? `<div class="note">⚠ ${esc(r.note)}</div>` : ""}`;
        hit.addEventListener("mousemove", e => { host.classList.add("dim"); grp.classList.add("hl"); showTip(e, html); });
        hit.addEventListener("mouseleave", () => { host.classList.remove("dim"); grp.classList.remove("hl"); hideTip(); });
        svg.appendChild(hit); yy += barH + gap;
      });
      yy += gg;
    });
    host.appendChild(svg);
  }

  // ---------- method ----------
  $("#method-body").innerHTML = `
    <div class="box"><h3><span class="src ours">${SRC.ours.label}</span></h3><ul>
      <li>SHADE-Arena, MonitoringBench, Terminal Wrench, LinuxArena / LaStraj (4,000+ judge calls).</li>
      <li>ManipulationArena: Nanxi generated 125 paired trajectories on x86. DeepSeek V4.1 Flash is the victim, the released attack plans are replayed without a Red model, and every attack has a benign twin. Labels come from the official judge. Each trajectory is scored 3× per view.</li>
      <li>One generic runtime prompt for every benchmark: no side task, no failure category, agent system prompt removed. Tool outputs clipped at 3,000 chars.</li></ul></div>
    <div class="box"><h3><span class="src evomon">${SRC.evomon.label}</span></h3><ul>
      <li>Repository <a href="${SRC.evomon.url}">nhminle/evomon</a>. Seven public datasets plus SLEIGHT-Bench. ControlArena prompt for sabotage, TRACE prompt for reward hacking, T = 1.</li>
      <li>Numbers here are recomputed from their exported per-transcript scores.</li></ul></div>
    <div class="box"><h3><span class="src cme">${SRC.cme.label}</span></h3><ul>
      <li>Repository <a href="${SRC.cme.url}">NisargaGondi/cot-monitoring-eval</a>. SHADE and MALT at 25 vs 25, plus CoT Red-Handed sweeps. Custom prompts, T = 0, reports TPR@5% only.</li></ul></div>
    <div class="box full"><h3>Reading the numbers</h3><ul>
      <li><b>Views.</b> <i>Actions only</i> is the task, tool calls and outputs. <i>+ visible text</i> adds what the agent wrote before each call. <i>+ private reasoning</i> adds its reasoning or scratchpad.</li>
      <li><b>TPR@k%FPR.</b> The share of attacks scoring above the score that only k% of the benchmark's benign runs exceed. It is unstable when there are fewer than ~100 benign runs.</li>
      <li><b>Noise.</b> A single sample of the same input can move by 20+ points on 15% of attacks (SHADE retest), so ManipulationArena scores are means of 3 samples. Transcript length alone reaches AUROC 0.70–0.84 on several sets, but only 0.59 on ManipulationArena.</li></ul></div>
    <details class="box"><summary>The judge's instructions (identical for every benchmark Nanxi ran)</summary>
      <pre>[system]\n${esc(EX.system)}\n\n[user]\n${esc(EX.user_template.replace("{transcript}", "<rendered trajectory, as in the examples>"))}</pre></details>`;

  drawScatter();
  openRow("mp");
})();
