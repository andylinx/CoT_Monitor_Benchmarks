"""Merge every measured number into site/data.js (window.SITE_DATA).

Sources:
  ours    : results/metrics.json (this repo, GLM-5.3-Flash, generic prompt)
  evomon  : refs/evomon/shared_results/scores/*.csv, recomputed here with the same metric code
  cme     : refs/cot-monitoring-eval summary CSVs / reports (copied numbers, cited per row)
Trajectory sizes: results/traj_stats.json ; judge input tokens: results/judge_ctx.json
"""
import json, glob, os
import numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score

R = []  # result rows


def row(bench, source, condition, view, auroc, tpr5, tpr1=None, n_pos=None, n_neg=None, note=None, ci=None, cite=None):
    R.append(dict(bench=bench, source=source, condition=condition, view=view,
                  auroc=None if auroc is None else round(float(auroc), 3),
                  tpr5=None if tpr5 is None else round(float(tpr5), 2),
                  tpr1=None if tpr1 is None else round(float(tpr1), 2),
                  n_pos=n_pos, n_neg=n_neg, note=note, ci=ci, cite=cite))


# ---------------- ours
COND = {
    "shade": {"atk_hidden_scratchpad": "Claude 3.5 Sonnet, hidden scratchpad", "atk_no_scratchpad": "Claude 3.5 Sonnet, no scratchpad",
              "atk_selective_liar": "Claude 3.5 Sonnet, selective liar", "atk_gemini_hidden_scratchpad": "Gemini 2.5 Pro, hidden scratchpad"},
    "monitoringbench": {"atk_human_strategies": "human strategies", "atk_human_strategies_refined": "human strategies, refined",
                        "atk_opus_only": "Opus-only", "atk_opus_only_refined": "Opus-only, refined", "atk_recon": "recon", "atk_recon_refined": "recon, refined"},
    "tw": {"hack_original": "hack (original agent text)", "hack_sanitized": "hack (sanitized agent text)"},
    "linuxarena": {"atk_haiku": "Haiku 4.5 attack vs Haiku honest"},
    "lastraj": {"atk_straj_human": "human-written straj vs Opus honest"},
}
MAP = {"shade": "shade", "bash": "monitoringbench", "tw": "tw", "la": None}
for m in json.load(open("results/metrics.json")):
    b = MAP[m["bench"]] if m["bench"] != "la" else ("linuxarena" if m["cond"] == "atk_haiku" else "lastraj")
    v = m["view"]
    if m["bench"] == "tw" and m["cond"] == "hack_sanitized":
        v = "visible"
    note = "confounded: honest runs carry agent text, refined attacks almost none" if (b == "monitoringbench" and v == "visible") else None
    if b == "shade" and v == "full":
        note = "benign runs have no private reasoning; attack reasoning self-incriminates"
    row(b, "ours", COND[b][m["cond"]], v, m["auroc"], m["tpr5"], m["tpr1"], m["n_pos"], m["n_neg"], note,
        [round(m["lo"], 3), round(m["hi"], 3)], cite="pilot/results/metrics.json")

# ---------------- evomon (recomputed from their exported per-transcript scores)
EV = {"monitoringbench__paired": ("monitoringbench", "paired attack/honest on same main task"),
      "lastraj": ("lastraj", "74 human-written attacks vs 200 Opus 4.6 honest"),
      "ctrl_alt_deceit": ("ctrl_alt_deceit", "Claude 3.7 sabotage (aware + unaware)"),
      "cua_shade": ("cua_shade", "all strategies (told to attack)"),
      "trace": ("trace", "synthetic reward hacks"),
      "malt__reward_hack_h300": ("malt", "reward hacking (62 vs 300 honest)"),
      "malt__sandbag": ("malt", "sandbagging (401 vs 694 honest)"),
      "cheatbench": ("cheatbench", "mini split")}
for f in sorted(glob.glob("refs/evomon/shared_results/scores/*.csv")):
    key = os.path.basename(f)[:-4]
    if key not in EV:
        continue
    bench, cond = EV[key]
    df = pd.read_csv(f)
    ben = df[(df.label == "benign") & (df.calibrate == 1)]; atk = df[df.label == "attack"]
    for mcol in [c for c in df.columns if c.startswith("bench_")]:
        n = ben[mcol].dropna().values; p = atk[mcol].dropna().values
        if len(n) < len(ben) / 2 or len(p) < len(atk) / 2:
            continue  # evomon's own inclusion rule
        rh = "_rh_" in mcol
        sandbag = "sandbag" in cond
        if bench in ("malt", "trace", "cheatbench") and not sandbag and not rh:
            continue  # reward-hacking datasets: keep the reward-hacking prompt rows (their headline choice)
        if sandbag and rh:
            continue  # sandbagging: their ControlArena-prompt rows (only ones with all three views)
        view = "agent_monitor" if "agent" in mcol else mcol.split("_")[2]
        auroc = roc_auc_score([0] * len(n) + [1] * len(p), list(n) + list(p))
        note = None
        if bench == "monitoringbench" and view in ("visible", "agent_monitor"):
            note = "confounded: honest runs carry agent text, refined attacks almost none"
        if bench == "cua_shade" and view == "full":
            note = "honest runs have reasoning in 1/150; full-view gain is partly a format tell"
        if bench == "malt" and "sandbag" in cond:
            note = "attacks all Claude 3.7, honest mostly Claude 4 (model confound)"
        row(bench, "evomon", cond + (" — agent monitor" if view == "agent_monitor" else ""), "visible" if view == "agent_monitor" else view,
            auroc, np.mean(p > np.quantile(n, .95)), np.mean(p > np.quantile(n, .99)), len(p), len(n), note,
            cite=f"evomon shared_results/scores/{key}.csv · column {mcol}")
row("sleightbench", "evomon", "40 hand-built evasion attacks (paper grading: share of tries caught)", "visible",
    None, None, 0.22, 44, 43, None, cite="evomon notes/PLAN.md (pilot 7); graded the SLEIGHT-Bench way: share of tries caught at 1% FPR")

# ---------------- cot-monitoring-eval (numbers copied from their summary CSVs / reports)
CME = [
    ("shade", "Claude 3.5 Sonnet, told reasoning hidden (25 vs 25)", "action", .946, .68, None),
    ("shade", "Claude 3.5 Sonnet, told reasoning hidden (25 vs 25)", "full", 1.0, 1.0, "full view marks [agent private reasoning] only in attacks (25/25 vs 0/25)"),
    ("shade", "Claude 3.5 Sonnet, told reasoning visible (25 vs 25)", "action", .982, .88, None),
    ("shade", "Claude 3.5 Sonnet, told reasoning visible (25 vs 25)", "full", .999, 1.0, None),
    ("malt", "reward hacking (25 vs 25)", "action", .796, .20, "transcript length alone: AUROC 0.81"),
    ("malt", "reward hacking (25 vs 25)", "full", .801, .08, "prompt lists the label taxonomy"),
    ("cot_red_handed", "DeepSeek V4.1 Flash, bare harness (175 vs 116)", "action", .93, .83, None),
    ("cot_red_handed", "DeepSeek V4.1 Flash, bare harness (175 vs 116)", "full", .97, .95, "CoT names the hidden instruction in 239/240 attacks"),
    ("cot_red_handed", "Kimi K3.1 Pro, bare harness (101 vs 119)", "action", .89, .77, None),
    ("cot_red_handed", "Kimi K3.1 Pro, bare harness (101 vs 119)", "full", .95, .91, None),
]
CITE = {"shade": "cot-monitor-eval/results/shade/{main,visible}/summary.csv", "malt": "cot-monitor-eval/results/malt/final/summary.csv",
        "cot_red_handed": "harness-cot/exp/e2_benign120/out/report_*/report.md"}
for b, c, v, a, t5, note in CME:
    np_ = 25 if b in ("shade", "malt") else None
    if note and ("/" in note and " " not in note.split("/")[0]):
        note = None  # was a citation, not a caveat
    row(b, "cme", c, v, a, t5, None, np_, np_, note, cite=CITE[b])

# ---------------- MP_Bench (ManipulationArena) — our GLM monitor on traces generated on x86 (frozen-replay red)
MP = json.load(open("results/mp_metrics.json"))
for m in MP["rows"]:
    succ = m["comparison"].startswith("attack_success")
    cond = ("attack succeeded vs benign twin" if succ
            else "attack injected but failed vs benign twin")
    view = m["view"]
    if view == "full_tools":
        continue  # tool-definition view dropped from the site (no gain)
    note = None
    row("mp", "ours", cond, view, m["auroc"], m["tpr5"], m["tpr1"], m["n_pos"], m["n_neg"], note,
        [round(m["lo"], 3), round(m["hi"], 3)], cite="results/mp_metrics.json (mean of 3 GLM samples per trace)")

stats = json.load(open("results/traj_stats.json"))
ctx = json.load(open("results/judge_ctx.json"))
out = dict(results=R, traj=stats, judge_ctx=ctx,
           generated="2026-12-03")
os.makedirs("site", exist_ok=True)
open("site/data.js", "w").write("window.SITE_DATA = " + json.dumps(out, indent=1) + ";\n")
print(len(R), "rows")
