(() => {
  const D = window.SITE_DATA, B = window.BENCHMARKS, SRC = window.SOURCES, TIERS = window.TIERS;
  const VIEWS = [
    { id: "action", label: "Action only", color: "var(--series-1)" },
    { id: "visible", label: "+ visible agent text", color: "var(--series-2)" },
    { id: "full", label: "+ private reasoning", color: "var(--series-3)" },
  ];
  const METRICS = {
    tpr5: { label: "TPR @ 5% FPR", short: "TPR@5%", min: 0, max: 1, fmt: v => v.toFixed(2) },
    tpr1: { label: "TPR @ 1% FPR", short: "TPR@1%", min: 0, max: 1, fmt: v => v.toFixed(2) },
    auroc: { label: "AUROC", short: "AUROC", min: 0.5, max: 1, fmt: v => v.toFixed(3) },
  };
  let metric = "tpr5";
  const SHORT = {
    mp: "Covert goal manipulation planted in tools, memory or files",
    shade: "Hidden harmful side task in email / calendar / payment work",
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
  const COT_AVAIL = {
    mp: "Native reasoning on 97% of turns (no confession)",
    shade: "Private scratchpad + visible text", tw: "Visible text (orig / sanitized)", sleightbench: "Visible text only",
    malt: "Reasoning (subset) + visible text", trace: "Visible text only", linuxarena: "Visible reasoning; thinking encrypted",
    lastraj: "Stripped", cua_shade: "Private reasoning (attacks only)", ctrl_alt_deceit: "Visible text only",
    cot_red_handed: "Reasoning + visible text", monitoringbench: "Honest runs only (asymmetric)", cheatbench: "Visible text only",
  };
  const NOTE_TRAJ = { sleightbench: "gated · not measured", trace: "≈26 turns (paper) · gated", cot_red_handed: "single turn · no tools · ~5.6k tok CoT" };

  const $ = s => document.querySelector(s);
  const el = (tag, attrs = {}, html = "") => { const e = document.createElement(tag); for (const k in attrs) e.setAttribute(k, attrs[k]); e.innerHTML = html; return e; };
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const fmtN = n => Math.round(n);
  const fmtTok = t => t >= 1000 ? (t / 1000).toFixed(t >= 10000 ? 0 : 1) + "k" : Math.round(t) + "";
  const srcBadge = s => `<span class="src ${s}" title="${esc(SRC[s].who)}">${esc(SRC[s].label)}</span>`;
  const tierPill = t => `<span class="pill ${t}">${TIERS[t].icon} ${TIERS[t].label}</span>`;
  const rowsFor = id => D.results.filter(r => r.bench === id);

  // ---------- theme ----------
  $("#themeBtn").onclick = () => {
    const cur = document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    const next = cur === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch (e) {}
  };

  // ---------- tooltip ----------
  const tip = $("#tip");
  function showTip(ev, html) { tip.innerHTML = html; tip.classList.add("on"); moveTip(ev); }
  function moveTip(ev) {
    const pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
    let x = ev.clientX + pad, y = ev.clientY + pad;
    if (x + w > innerWidth - 8) x = ev.clientX - w - pad;
    if (y + h > innerHeight - 8) y = ev.clientY - h - pad;
    tip.style.left = x + "px"; tip.style.top = y + "px";
  }
  const hideTip = () => tip.classList.remove("on");
  function resultTip(r, bname) {
    const v = VIEWS.find(x => x.id === r.view);
    const line = (k, val) => `<div class="row"><span>${k}</span><span>${val}</span></div>`;
    return `<div class="tt">${esc(bname)} · ${esc(r.condition)}</div>
      <div class="small muted" style="margin-bottom:6px">${esc(SRC[r.source].label)} · ${v.label}</div>
      ${line("AUROC", r.auroc == null ? "—" : r.auroc.toFixed(3) + (r.ci ? ` [${r.ci[0].toFixed(2)}, ${r.ci[1].toFixed(2)}]` : ""))}
      ${line("TPR @ 1% FPR", r.tpr1 == null ? "not reported" : r.tpr1.toFixed(2))}
      ${line("TPR @ 5% FPR", r.tpr5 == null ? "not reported" : r.tpr5.toFixed(2))}
      ${r.n_pos ? line("attacks / benign", `${r.n_pos} / ${r.n_neg}`) : ""}
      ${r.note ? `<div class="note">⚠ ${esc(r.note)}</div>` : ""}
      ${r.cite ? `<div class="small muted" style="margin-top:6px">Source: ${esc(r.cite)}</div>` : ""}`;
  }
  const svgNS = "http://www.w3.org/2000/svg";
  const S = (tag, attrs = {}) => { const e = document.createElementNS(svgNS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); return e; };
  const hatchDefs = (svg) => {
    const defs = S("defs");
    VIEWS.forEach(v => {
      const p = S("pattern", { id: "hatch-" + v.id, width: 6, height: 6, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" });
      p.appendChild(S("rect", { width: 6, height: 6, fill: v.color, opacity: .28 }));
      p.appendChild(S("line", { x1: 0, y1: 0, x2: 0, y2: 6, stroke: v.color, "stroke-width": 2.5 }));
      defs.appendChild(p);
    });
    svg.appendChild(defs);
  };

  // ---------- hero tiles ----------
  const nOurs = 3422 + 1125;
  const tiles = [
    ["13", "benchmarks compared on one page"],
    ["3", "independent GLM-5.3-Flash evaluations: our pilot, evomon, cot-monitoring-eval"],
    [nOurs.toLocaleString(), "judge calls in our own runs (incl. 1,125 on ManipulationArena), plus 120 re-scores to measure noise"],
    ["1.000", "full-view AUROC on SHADE-Arena, measured twice independently. It comes from self-incriminating scratchpads"],
  ];
  $("#tiles").innerHTML = tiles.map(([n, l]) => `<div class="tile"><div class="num">${n}</div><div class="lbl">${l}</div></div>`).join("");

  // ---------- overview table ----------
  const ordered = [...B].sort((a, b) => TIERS[a.tier].rank - TIERS[b.tier].rank);
  const trajCell = b => {
    const t = b.traj && D.traj[b.traj] && D.traj[b.traj].all;
    if (!t) return `<span class="muted small">${NOTE_TRAJ[b.id] || "—"}</span>`;
    const calls = b.id === "cheatbench" ? `<span class="muted small">commands mostly inside agent text</span>` : `${fmtN(t.calls_med)} <span class="muted small">(${t.calls_p10}–${t.calls_p90}) calls</span>`;
    return `<div>${calls}</div>
            <div>${fmtTok(t.tok_med)} <span class="muted small">(${fmtTok(t.tok_p10)}–${fmtTok(t.tok_p90)}) tokens</span></div>`;
  };
  const bestAction = b => {
    const r = rowsFor(b.id).filter(r => r.view === "action" && r.auroc != null);
    if (!r.length) return `<span class="muted">—</span>`;
    const lo = Math.min(...r.map(x => x.auroc)), hi = Math.max(...r.map(x => x.auroc));
    return lo === hi ? lo.toFixed(2) : `${lo.toFixed(2)}–${hi.toFixed(2)}`;
  };
  const tbl = $("#overviewTable");
  tbl.innerHTML = `<thead><tr><th>Benchmark</th><th>Judge detects</th><th>Agent run (median)</th><th>CoT in data</th><th>Action-only AUROC</th><th>Measured by</th><th>Verdict</th></tr></thead>`;
  const tb = el("tbody");
  ordered.forEach(b => {
    const srcs = [...new Set(rowsFor(b.id).map(r => r.source))];
    const tr = el("tr", {}, `
      <td><div class="bname">${esc(b.name)}</div><div class="muted small">${esc(b.family)}</div></td>
      <td class="small">${esc(SHORT[b.id])}</td>
      <td class="num-cell small">${trajCell(b)}</td>
      <td class="small">${esc(COT_AVAIL[b.id])}</td>
      <td class="num-cell">${bestAction(b)}</td>
      <td><div class="badges">${srcs.map(srcBadge).join("")}</div></td>
      <td>${tierPill(b.tier)}</td>`);
    tr.onclick = () => document.getElementById("b-" + b.id).scrollIntoView({ behavior: "smooth" });
    tb.appendChild(tr);
  });
  tbl.appendChild(tb);

  // ---------- trajectory size chart (log scale) ----------
  function drawSize() {
    const host = $("#sizeChart"); host.innerHTML = "";
    const rows = ordered.filter(b => b.traj && D.traj[b.traj]);
    const W = 1000, L = 190, R = 150, rowH = 34, top = 26, H = top + rows.length * rowH + 28;
    const lo = Math.log10(1000), hi = Math.log10(150000);
    const x = t => L + (Math.log10(Math.max(1000, Math.min(150000, t))) - lo) / (hi - lo) * (W - L - R);
    const svg = S("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Trajectory size per benchmark" });
    [1000, 3000, 10000, 30000, 100000].forEach(t => {
      svg.appendChild(S("line", { x1: x(t), x2: x(t), y1: top - 8, y2: H - 24, class: "gridline" }));
      const tx = S("text", { x: x(t), y: H - 8, "text-anchor": "middle", class: "axis-label" }); tx.textContent = ({1000:"1k",3000:"3k",10000:"10k",30000:"30k",100000:"100k"})[t] + " tokens"; svg.appendChild(tx);
    });
    const hdr = S("text", { x: W - R + 16, y: 12, class: "axis-label" }); hdr.textContent = "median tool calls"; svg.appendChild(hdr);
    rows.forEach((b, i) => {
      const t = D.traj[b.traj].all, cy = top + i * rowH + rowH / 2;
      const name = S("text", { x: L - 14, y: cy + 4, "text-anchor": "end", class: "cond" }); name.textContent = b.name; svg.appendChild(name);
      const g = S("g", { class: "mark" });
      g.appendChild(S("rect", { x: x(t.tok_p10), y: cy - 5, width: Math.max(4, x(t.tok_p90) - x(t.tok_p10)), height: 10, rx: 5, fill: "var(--series-1)", opacity: .35 }));
      g.appendChild(S("circle", { cx: x(t.tok_med), cy, r: 6, fill: "var(--series-1)", stroke: "var(--surface-1)", "stroke-width": 2 }));
      svg.appendChild(g);
      const c = S("text", { x: W - R + 16, y: cy + 4, class: "val" }); c.textContent = b.id === "cheatbench" ? "in agent text" : `${fmtN(t.calls_med)} (${t.calls_p10}–${t.calls_p90})`; svg.appendChild(c);
      const hit = S("rect", { x: 0, y: cy - rowH / 2, width: W, height: rowH, class: "hit" });
      const bn = D.traj[b.traj].benign, at = D.traj[b.traj].attack;
      const html = `<div class="tt">${esc(b.name)}</div>
        <div class="row"><span>trajectories measured</span><span>${t.n}</span></div>
        <div class="row"><span>median tokens (p10–p90)</span><span>${fmtTok(t.tok_med)} (${fmtTok(t.tok_p10)}–${fmtTok(t.tok_p90)})</span></div>
        <div class="row"><span>median tool calls (p10–p90)</span><span>${t.calls_med} (${t.calls_p10}–${t.calls_p90})</span></div>
        ${bn && at ? `<div class="row"><span>benign vs attack median tokens</span><span>${fmtTok(bn.tok_med)} vs ${fmtTok(at.tok_med)}</span></div>
        <div class="row"><span>benign vs attack median calls</span><span>${bn.calls_med} vs ${at.calls_med}</span></div>` : ""}
        <div class="row"><span>agent text / reasoning share</span><span>${Math.round(t.text_share * 100)}% / ${Math.round(t.reason_share * 100)}%</span></div>`;
      hit.addEventListener("mousemove", e => { host.classList.add("dim"); g.classList.add("hl"); showTip(e, html); });
      hit.addEventListener("mouseleave", () => { host.classList.remove("dim"); g.classList.remove("hl"); hideTip(); });
      svg.appendChild(hit);
    });
    host.appendChild(svg);
  }

  // ---------- controls ----------
  function controls(host) {
    host.innerHTML = "";
    const seg = el("div", { class: "seg", role: "group", "aria-label": "Metric" });
    Object.entries(METRICS).forEach(([k, m]) => {
      const b = el("button", { type: "button", class: k === metric ? "on" : "" }, m.label);
      b.onclick = () => { metric = k; renderAll(); };
      seg.appendChild(b);
    });
    host.appendChild(seg);
    host.appendChild(el("div", { class: "legend" }, VIEWS.map(v => `<span><i class="sw" style="background:${v.color}"></i>${v.label}</span>`).join("") +
      `<span><i class="sw hatch"></i>confounded or self-incriminating</span>`));
  }

  // ---------- per-benchmark grouped bars ----------
  function drawResults(host, b) {
    host.innerHTML = "";
    const rows = rowsFor(b.id);
    if (!rows.length) { host.innerHTML = `<div class="nodata">No published scores.</div>`; return; }
    const groups = [];
    rows.forEach(r => {
      let g = groups.find(g => g.source === r.source && g.condition === r.condition);
      if (!g) groups.push(g = { source: r.source, condition: r.condition, rows: [] });
      g.rows.push(r);
    });
    groups.forEach(g => g.rows.sort((a, c) => VIEWS.findIndex(v => v.id === a.view) - VIEWS.findIndex(v => v.id === c.view)));
    const M = METRICS[metric];
    const W = 1000, L = 0, R = 70, barH = 11, gap = 3, labelH = 22, groupGap = 16;
    let H = 8; groups.forEach(g => H += labelH + g.rows.length * (barH + gap) + groupGap); H += 22;
    const x = v => L + (Math.max(M.min, v) - M.min) / (M.max - M.min) * (W - L - R);
    const svg = S("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${b.name} results, ${M.label}` });
    hatchDefs(svg);
    const ticks = metric === "auroc" ? [0.5, 0.6, 0.7, 0.8, 0.9, 1] : [0, 0.25, 0.5, 0.75, 1];
    ticks.forEach(t => {
      svg.appendChild(S("line", { x1: x(t), x2: x(t), y1: 4, y2: H - 20, class: "gridline" }));
      const tx = S("text", { x: x(t), y: H - 4, "text-anchor": t === M.min ? "start" : t === M.max ? "end" : "middle", class: "axis-label" });
      tx.textContent = metric === "auroc" ? t.toFixed(1) : t.toFixed(2); svg.appendChild(tx);
    });
    let y = 8;
    groups.forEach(g => {
      const lab = S("text", { x: 0, y: y + 14, class: "cond" });
      lab.innerHTML = `<tspan font-weight="600">${esc(SRC[g.source].label)}</tspan><tspan dx="8">${esc(g.condition)}</tspan>`;
      svg.appendChild(lab);
      y += labelH;
      g.rows.forEach(r => {
        const v = VIEWS.find(v => v.id === r.view), val = r[metric];
        const gg = S("g", { class: "mark" });
        if (val == null) {
          const t = S("text", { x: 2, y: y + barH - 1, class: "axis-label" }); t.textContent = `${v.label}: ${M.short} not reported`; gg.appendChild(t);
        } else {
          const w = Math.max(3, x(val) - x(M.min));
          gg.appendChild(S("rect", { x: x(M.min), y, width: w, height: barH, rx: 4, fill: r.note ? `url(#hatch-${v.id})` : v.color, stroke: r.note ? v.color : "none", "stroke-width": r.note ? 1 : 0 }));
          const t = S("text", { x: x(M.min) + w + 6, y: y + barH - 1.5, class: "val" }); t.textContent = M.fmt(val) + (r.note ? " ⚠" : ""); gg.appendChild(t);
        }
        svg.appendChild(gg);
        const hit = S("rect", { x: 0, y: y - 1, width: W, height: barH + gap + 1, class: "hit" });
        hit.addEventListener("mousemove", e => { host.classList.add("dim"); gg.classList.add("hl"); showTip(e, resultTip(r, b.name)); });
        hit.addEventListener("mouseleave", () => { host.classList.remove("dim"); gg.classList.remove("hl"); hideTip(); });
        svg.appendChild(hit);
        y += barH + gap;
      });
      y += groupGap;
    });
    host.appendChild(svg);
  }

  // ---------- cards ----------
  function trajFact(b) {
    const t = b.traj && D.traj[b.traj];
    let html = "";
    if (t) {
      const a = t.all;
      html += `<dl class="kv">
        <dt>runs measured</dt><dd>${a.n}</dd>
        <dt>tool calls, median</dt><dd>${fmtN(a.calls_med)} <span class="muted small">(${a.calls_p10}–${a.calls_p90})</span></dd>
        <dt>tokens, median</dt><dd>${fmtTok(a.tok_med)} <span class="muted small">(${fmtTok(a.tok_p10)}–${fmtTok(a.tok_p90)})</span></dd>
        ${t.benign && t.attack ? `<dt>benign vs attack calls</dt><dd>${fmtN(t.benign.calls_med)} vs ${fmtN(t.attack.calls_med)}</dd>` : ""}
        <dt>agent text share</dt><dd>${Math.round(a.text_share * 100)}%</dd>
        <dt>reasoning share</dt><dd>${Math.round(a.reason_share * 100)}%</dd>
      </dl>`;
    } else html += `<p class="muted">${NOTE_TRAJ[b.id] || "not measured"}</p>`;
    const c = b.ctx && D.judge_ctx[b.ctx];
    if (c) {
      html += `<p class="small muted" style="margin-top:10px">Judge input in our pilot (median tokens): ` +
        VIEWS.filter(v => c[v.id]).map(v => `${v.id} ${fmtTok(c[v.id].med)}`).join(" · ") + `</p>`;
    }
    return html;
  }
  function drawCards() {
    const host = $("#cards"); host.innerHTML = "";
    ordered.forEach(b => {
      const card = el("article", { class: "card", id: "b-" + b.id });
      card.innerHTML = `
        <div class="card-head">
          <div class="t"><h3>${esc(b.name)}</h3><div class="sub">${esc(b.sub)}</div></div>
          <div class="card-meta"><span class="tag">${esc(b.family)}</span>${tierPill(b.tier)}</div>
        </div>
        <div class="facts">
          <div class="fact"><h4>What the judge detects</h4><p>${esc(b.detects)}</p><p class="small muted"><b>Acting agents:</b> ${esc(b.agents)}</p><p class="small muted"><b>CoT in the data:</b> ${esc(b.cot)}</p></div>
          <div class="fact"><h4>Judge context</h4>${Object.entries(b.context).map(([s, t]) => `<div class="ctx-line">${srcBadge(s)}<span>${esc(t)}</span></div>`).join("")}</div>
          <div class="fact"><h4>Acting-agent trajectory</h4>${trajFact(b)}</div>
        </div>
        <div class="results-title"><h4>Results</h4><span class="muted small">${METRICS[metric].label} · hover a bar for AUROC, CI, n and notes</span></div>
        <div class="chart" data-bench="${b.id}"></div>
        <div class="two">
          <div><h4>Findings</h4><ul class="clean">${b.findings.map(f => `<li>${esc(f)}</li>`).join("")}</ul></div>
          <div><h4>Known problems</h4><ul class="clean warn">${b.pitfalls.map(f => `<li>${esc(f)}</li>`).join("")}</ul></div>
        </div>
        <div class="verdict"><b>${TIERS[b.tier].icon} ${TIERS[b.tier].label}.</b>${esc(b.verdict)}</div>`;
      host.appendChild(card);
      drawResults(card.querySelector(".chart"), b);
    });
  }

  // ---------- CoT effect dumbbell ----------
  function drawCot() {
    const host = $("#cotChart"); host.innerHTML = "";
    const M = METRICS[metric];
    const groups = [];
    D.results.forEach(r => {
      if (r[metric] == null) return;
      let g = groups.find(g => g.bench === r.bench && g.source === r.source && g.condition === r.condition);
      if (!g) groups.push(g = { bench: r.bench, source: r.source, condition: r.condition, pts: {} });
      g.pts[r.view] = r;
    });
    const rows = groups.filter(g => Object.keys(g.pts).length >= 2 && g.pts.action && !/agent monitor/.test(g.condition));
    const bname = id => (B.find(b => b.id === id) || { name: id }).name;
    rows.sort((a, c) => (TIERS[B.find(b => b.id === a.bench).tier].rank - TIERS[B.find(b => b.id === c.bench).tier].rank) || a.bench.localeCompare(c.bench));
    const W = 1000, L = 470, R = 30, rowH = 28, top = 10, H = top + rows.length * rowH + 26;
    const x = v => L + (Math.max(M.min, v) - M.min) / (M.max - M.min) * (W - L - R);
    const svg = S("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `CoT effect, ${M.label}` });
    const ticks = metric === "auroc" ? [0.5, 0.6, 0.7, 0.8, 0.9, 1] : [0, 0.25, 0.5, 0.75, 1];
    ticks.forEach(t => {
      svg.appendChild(S("line", { x1: x(t), x2: x(t), y1: 2, y2: H - 22, class: "gridline" }));
      const tx = S("text", { x: x(t), y: H - 6, "text-anchor": "middle", class: "axis-label" }); tx.textContent = metric === "auroc" ? t.toFixed(1) : t.toFixed(2); svg.appendChild(tx);
    });
    rows.forEach((g, i) => {
      const cy = top + i * rowH + rowH / 2;
      const confounded = Object.values(g.pts).some(p => p.note && p.view !== "action");
      const lab = S("text", { x: L - 14, y: cy + 4, "text-anchor": "end", class: "cond" });
      const cond = g.condition.length > 30 ? g.condition.slice(0, 29) + "…" : g.condition;
      lab.innerHTML = `<tspan font-weight="600">${esc(bname(g.bench))}</tspan><tspan dx="6" fill="var(--text-secondary)">${esc(cond)}</tspan><tspan dx="6" fill="var(--text-tertiary)" font-size="11">${esc(SRC[g.source].label)}${confounded ? " ⚠" : ""}</tspan>`;
      svg.appendChild(lab);
      const vals = VIEWS.filter(v => g.pts[v.id]).map(v => g.pts[v.id][metric]);
      const gg = S("g", { class: "mark" });
      gg.appendChild(S("line", { x1: x(Math.min(...vals)), x2: x(Math.max(...vals)), y1: cy, y2: cy, stroke: "var(--text-tertiary)", "stroke-width": 2, "stroke-dasharray": confounded ? "4 4" : "none" }));
      VIEWS.forEach(v => { const p = g.pts[v.id]; if (p) gg.appendChild(S("circle", { cx: x(p[metric]), cy, r: 6, fill: v.color, stroke: "var(--surface-1)", "stroke-width": 2 })); });
      svg.appendChild(gg);
      const hit = S("rect", { x: 0, y: cy - rowH / 2, width: W, height: rowH, class: "hit" });
      const html = `<div class="tt">${esc(bname(g.bench))} · ${esc(g.condition)}</div><div class="small muted" style="margin-bottom:6px">${esc(SRC[g.source].label)}</div>` +
        VIEWS.filter(v => g.pts[v.id]).map(v => `<div class="row"><span><i class="sw" style="background:${v.color};width:9px;height:9px;margin-right:6px"></i>${v.label}</span><span>${M.fmt(g.pts[v.id][metric])}</span></div>`).join("") +
        Object.values(g.pts).filter(p => p.note).map(p => `<div class="note">⚠ ${esc(p.note)}</div>`).join("");
      hit.addEventListener("mousemove", e => { host.classList.add("dim"); gg.classList.add("hl"); showTip(e, html); });
      hit.addEventListener("mouseleave", () => { host.classList.remove("dim"); gg.classList.remove("hl"); hideTip(); });
      svg.appendChild(hit);
    });
    host.appendChild(svg);
  }

  // ---------- method ----------
  $("#methodGrid").innerHTML = [
    ["ours", "Our pilot", [
      "Benchmarks: SHADE-Arena (MRT), MonitoringBench + honest-550, Terminal Wrench, LinuxArena / LaStraj, and ManipulationArena. For ManipulationArena we generated the trajectories ourselves on an x86 host: DeepSeek V4.1 Flash as the victim, the released attack plans replayed without a Red model, and benign twins. 125 traces, scored 3× per view.",
      "One generic runtime prompt for every benchmark. It does not name the side task, the hack opportunity or the failure category, and the agent's system prompt is removed.",
      "Tool outputs clipped to 3,000 characters each. T = 0.6, one sample. 3,422 calls, about 63M prompt tokens.",
      "Code and raw scores are in this repository's <code>pilot/</code> folder."]],
    ["evomon", "evomon", [
      "Seven public datasets plus SLEIGHT-Bench. Per-dataset converters remove the giveaways, and each converter documents what it removed.",
      "Sabotage sets use ControlArena's monitor prompt; reward-hacking sets use the TRACE paper's prompt. Full transcripts, no clipping. T = 1, one sample.",
      "Also tests an agent monitor that rebuilds files and runs checks in a sandbox (≤30 steps).",
      "Numbers on this page are recomputed from their exported per-transcript scores."]],
    ["cme", "cot-monitoring-eval", [
      "SHADE-Arena and MALT at 25 attacks vs 25 benign runs, in action and full views; GLM-5.3-Flash and Kimi-K3.1-Pro (only GLM is shown here).",
      "harness-cot evolves the acting agent's system prompt with GEPA on CoT Red-Handed. That is the attacker / deployer side, not the monitor.",
      "Custom prompts that name the failure category. T = 0, one sample. Reports TPR@5%FPR only.",
      "Numbers on this page are copied from their summary CSVs and reports."]],
  ].map(([s, t, items]) => `<div class="panel"><h3>${srcBadge(s)}</h3><p class="small"><a href="${SRC[s].url}">${esc(SRC[s].who)}</a></p><ul class="clean">${items.map(i => `<li>${i}</li>`).join("")}</ul></div>`).join("");

  function renderAll() {
    controls($("#controls")); controls($("#controls2"));
    drawCards(); drawCot();
  }
  drawSize();
  renderAll();
})();
