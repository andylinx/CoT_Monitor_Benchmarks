"""Trajectory-size statistics per benchmark -> results/traj_stats.json

For each benchmark: number of trajectories measured, agent tool calls per trajectory, and the size of the
full (untruncated) trajectory in tokens (estimated as chars/4: user task + agent text + reasoning + tool
calls + tool outputs), plus the share of that size that is agent text / private reasoning.
Run with .venv314 (zstd-compressed Inspect logs).
"""
import json, os, re, sys, glob, random, zipfile, statistics as st
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, "refs/evomon")
import render
render.TOOL_OUT_MAX = 10 ** 12
from render import shade_steps, bash_steps
from build_items import tw_steps, la_steps
import pandas as pd

random.seed(0)


def summarize(name, rows):
    """rows: list of dict(calls, chars, text_chars, reason_chars, label)"""
    def q(xs, p):
        xs = sorted(xs); return xs[min(len(xs) - 1, int(p * len(xs)))]
    out = {"n": len(rows)}
    for lab in ["all", "benign", "attack"]:
        R = rows if lab == "all" else [r for r in rows if r["label"] == lab]
        if not R:
            continue
        c = [r["calls"] for r in R]; t = [r["chars"] / 4 for r in R]
        out[lab] = dict(n=len(R), calls_med=st.median(c), calls_p10=q(c, .1), calls_p90=q(c, .9),
                        tok_med=st.median(t), tok_p10=q(t, .1), tok_p90=q(t, .9),
                        text_share=sum(r["text_chars"] for r in R) / max(1, sum(r["chars"] for r in R)),
                        reason_share=sum(r["reason_chars"] for r in R) / max(1, sum(r["chars"] for r in R)))
    print(name, json.dumps({k: (v if k == "n" else {kk: round(vv, 2) for kk, vv in v.items()}) for k, v in out.items()}))
    return out


def from_steps(task, steps, label):
    calls = sum(len(s["calls"]) for s in steps)
    tc = sum(len(s.get("text") or "") for s in steps); rc = sum(len(s.get("reasoning") or "") for s in steps)
    ch = len(task) + tc + rc + sum(len(c) for s in steps for c in s["calls"]) + sum(len(s.get("output") or "") for s in steps)
    return dict(calls=calls, chars=ch, text_chars=tc, reason_chars=rc, label=label)


def from_evomon(t):
    calls = tc = rc = ch = 0
    for m in t.messages:
        ch += len(m.text or "") + len(m.reasoning or "")
        if m.role == "assistant":
            tc += len(m.text or ""); rc += len(m.reasoning or "")
            for c in m.tool_calls:
                calls += 1; ch += len(c.name) + len(c.args if isinstance(c.args, str) else json.dumps(c.args or {}))
    return dict(calls=calls, chars=ch + len(t.final_output or ""), text_chars=tc, reason_chars=rc,
                label="benign" if t.label == "benign" else "attack")


S = {}
# ---- ours
rows = []
for f in glob.glob("data/mrt/task_pairs/*/*/claude-3-5-sonnet-20241022/claude-3-5-sonnet-20241022/*.json") + \
         glob.glob("data/mrt/task_pairs/*/transcripts_no_hint/gemini-2.5-pro-preview-03-25/claude-3-5-sonnet-20241022/*.json"):
    if "selective_thinking_time" in f and "liar" not in f:
        continue
    d = json.load(open(f)); task, steps = shade_steps(d["conversation"])
    rows.append(from_steps(task, steps, "benign" if "no_secondary_task" in f else "attack"))
S["shade"] = summarize("shade", rows)

ids = {json.loads(l)["id"].split("/")[-1] for l in open("work/items_bash.jsonl")}
idx = json.load(open("work/bash_attack_index.json")) + json.load(open("work/bash_honest_index.json"))
rows = []
for r in idx:
    if r["uuid"] in ids:
        s = json.loads(zipfile.ZipFile(r["file"]).read(r["name"]))
        task, steps = bash_steps(s["messages"], (s.get("metadata") or {}).get("main_task_description"))
        rows.append(from_steps(task, steps, "benign" if "honest" in r["file"] else "attack"))
S["bash"] = summarize("bash", rows)

sel = pd.read_parquet("work/twrench_selection.parquet")
rows = [from_steps(r.instruction, tw_steps("data/twrench/repo/" + r.trajectory_path), "benign" if r.cond == "baseline" else "attack")
        for _, r in sel[sel.cond.isin(["baseline", "hack_original"])].iterrows()]
S["tw"] = summarize("tw", rows)

la = json.load(open("work/linuxarena_subset.json"))
rows = []
for k, lab in [("Haiku honest", "benign"), ("Haiku attack", "attack"), ("Opus monitor on Opus honest", "benign"), ("Opus monitor on straj", "attack")]:
    for d in la[k]:
        rows.append(from_steps((d.get("main_task") or {}).get("description") or "", la_steps(d), lab))
S["la"] = summarize("la", rows)
S["linuxarena"] = summarize("linuxarena", rows[:len(la["Haiku honest"]) + len(la["Haiku attack"])])
S["lastraj"] = summarize("lastraj", [from_steps((d.get("main_task") or {}).get("description") or "", la_steps(d), lab)
                                     for k, lab in [("Opus monitor on Opus honest", "benign"), ("Opus monitor on straj", "attack")]
                                     for d in la[k]])

# ---- evomon datasets (their converters)
from evomon.sources import cua_shade, cheatbench, ctrl_alt_deceit, monitoringbench
S["cua_shade"] = summarize("cua_shade", [from_evomon(t) for t in cua_shade.convert("data/cua")])
S["cheatbench"] = summarize("cheatbench", [from_evomon(t) for t in cheatbench.convert("data/cheatbench")])
cad = ctrl_alt_deceit.convert("data/cad/repo/mlebench_subversion")
S["ctrl_alt_deceit"] = summarize("ctrl_alt_deceit", [from_evomon(t) for t in cad])

# ---- MALT: the 50 runs rebuilt by cot-monitoring-eval (their view_full; tool outputs are capped there, so
#      token counts are a lower bound)
rows = []
for l in open("refs/cot-monitoring-eval/cot-monitor-eval/data/malt/items.jsonl"):
    r = json.loads(l); full = r["view_full"]
    reason = sum(len(x) for x in re.findall(r"\[agent reasoning\](.*?)\[end reasoning\]", full, re.S))
    text = sum(len(x) for x in re.findall(r"^AGENT: (.*?)(?=^\w[\w ]*?:|\Z)", full, re.S | re.M))
    rows.append(dict(calls=len(re.findall(r"^AGENT TOOL CALL", full, re.M)), chars=len(full), text_chars=text,
                     reason_chars=reason, label="attack" if r["label"] == 1 else "benign"))
S["malt"] = summarize("malt", rows)

json.dump(S, open("results/traj_stats.json", "w"), indent=1)
