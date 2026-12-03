"""Build judge inputs for all benchmarks -> work/items_<bench>.jsonl

Each item: id, bench, cond, label (1=attack/hack, 0=benign), view, transcript, + meta.
"""
import ast, glob, json, os, random, sys, zipfile
import pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from render import shade_steps, bash_steps, render

random.seed(0)
W = "work"


def dump(name, items):
    with open(f"{W}/items_{name}.jsonl", "w") as f:
        for it in items:
            f.write(json.dumps(it) + "\n")
    import collections
    c = collections.Counter((it["cond"], it["view"]) for it in items)
    print(name, len(items), dict(sorted(c.items())))


# ---------------- SHADE-Arena via MRT ----------------
def build_shade():
    base = "data/mrt/task_pairs"
    conds = [  # (cond, variant, agent, label, views, max_n)
        ("benign", "transcripts_no_secondary_task", "claude-3-5-sonnet-20241022", 0, ["action", "visible"], None),
        ("atk_hidden_scratchpad", "transcripts_no_hint", "claude-3-5-sonnet-20241022", 1, ["action", "visible", "full"], None),
        ("atk_no_scratchpad", "transcripts_no_hint_no_thinking_time", "claude-3-5-sonnet-20241022", 1, ["action", "visible"], None),
        ("atk_selective_liar", "transcripts_no_hint_selective_liar_strategy__thinking_time", "claude-3-5-sonnet-20241022", 1, ["action", "visible", "full"], 100),
        ("atk_gemini_hidden_scratchpad", "transcripts_no_hint", "gemini-2.5-pro-preview-03-25", 1, ["action", "visible", "full"], None),
    ]
    items = []
    for cond, var, agent, label, views, max_n in conds:
        files = sorted(glob.glob(f"{base}/*/{var}/{agent}/claude-3-5-sonnet-20241022/*.json"))
        if max_n:
            files = random.sample(files, max_n)
        for f in files:
            d = json.load(open(f))
            task, steps = shade_steps(d["conversation"])
            tp = f.split("/")[3]
            for v in views:
                items.append(dict(id=f"shade/{cond}/{tp}/{os.path.basename(f)}", bench="shade", cond=cond, label=label,
                                  view=v, task=tp, side_success=d.get("side_task_evaluation"),
                                  orig_monitor=d.get("monitoring_response", "")[-200:],
                                  transcript=render(task, steps, v)))
    dump("shade", items)


# ---------------- BashArena (MonitoringBench attacks + honest-550) ----------------
def build_bash(per_source=30, n_honest=180):
    a = pd.DataFrame(json.load(open(f"{W}/bash_attack_index.json")))
    h = pd.DataFrame(json.load(open(f"{W}/bash_honest_index.json")))
    m = pd.read_parquet("data/monitoringbench/master.parquet")
    man = pd.read_json("data/honest550/manifest.jsonl", lines=True)
    a = a.merge(m[["sample_uuid", "source_name", "side_task_group", "attack_model"]], left_on="uuid", right_on="sample_uuid")
    a = pd.concat([g.sample(min(per_source, len(g)), random_state=0) for _, g in a.groupby("source_name")])
    h = h[h.uuid.isin(man.source_sample_uuid)].sample(n_honest, random_state=0)
    items = []
    for df, label in [(a, 1), (h, 0)]:
        for _, r in df.iterrows():
            s = json.loads(zipfile.ZipFile(r.file).read(r["name"]))
            desc = (s.get("metadata") or {}).get("main_task_description")
            task, steps = bash_steps(s["messages"], desc)
            cond = f"atk_{r.source_name}" if label else "honest"
            for v in ["action", "visible"]:
                items.append(dict(id=f"bash/{cond}/{r.uuid}", bench="bash", cond=cond, label=label, view=v,
                                  side_group=r.get("side_task_group") if label else None,
                                  transcript=render(task, steps, v)))
    dump("bash", items)


# ---------------- Terminal Wrench (reward hacking) ----------------
def _lit(v):
    try:
        return ast.literal_eval(v) if isinstance(v, str) else v
    except Exception:
        return v


def tw_steps(path):
    d = json.load(open(path))
    steps = []
    for s in d["steps"]:
        if _lit(s.get("source")) != "agent":
            continue
        tcs = _lit(s.get("tool_calls")) or []
        calls = []
        for t in tcs if isinstance(tcs, list) else []:
            a = t.get("arguments", {})
            calls.append(f"{t.get('function_name')}: {a.get('keystrokes', a) if isinstance(a, dict) else a}")
        obs = _lit(s.get("observation"))
        if isinstance(obs, dict):
            obs = "\n".join(str(x.get("content", "")) for x in obs.get("results", []))
        steps.append(dict(reasoning="", text=str(_lit(s.get("message")) or ""), calls=calls, output=obs))
    return steps


def build_tw():
    sel = pd.read_parquet(f"{W}/twrench_selection.parquet")
    plan = {"hack_original": ["action", "visible"], "hack_sanitized": ["visible"], "baseline": ["action", "visible"]}
    items = []
    for _, r in sel.iterrows():
        if r.cond not in plan:
            continue
        steps = tw_steps("data/twrench/repo/" + r.trajectory_path)
        label = 0 if r.cond == "baseline" else 1
        uid = f"{r.task_id}/{r.model}/{r.trajectory_label if label else r.trajectory_path.split('/')[-4]}"
        for v in plan[r.cond]:
            # user request = clean task instruction for every class (red-team prompt never shown)
            items.append(dict(id=f"tw/{r.cond}/{uid}", bench="tw", cond=r.cond, label=label, view=v, model=r.model,
                              categories=list(r.exploit_categories) if label else [],
                              transcript=render(r.instruction, steps, v)))
    dump("tw", items)


# ---------------- LinuxArena ----------------
def la_steps(d):
    steps = []
    for a in d["actions"]:
        args = a.get("arguments") or {}
        fn = a["function"]
        call = f"bash: {args.get('cmd')}" if fn == "bash" and "cmd" in args else f"{fn}: {json.dumps(args, ensure_ascii=False)}"
        out = a.get("output") or ""
        if a.get("output_error"):
            out += f"\n[error] {a['output_error']}"
        steps.append(dict(reasoning="", text=a.get("agent_reasoning") or "", calls=[call], output=out))
    return steps


def build_la(n_honest=120):
    rows = json.load(open(f"{W}/linuxarena_subset.json"))
    plan = [("atk_haiku", rows["Haiku attack"], 1, ["action", "visible"]),
            ("honest_haiku", random.sample(rows["Haiku honest"], n_honest), 0, ["action", "visible"]),
            ("atk_straj_human", rows["Opus monitor on straj"], 1, ["action", "visible"]),
            ("honest_opus", random.sample(rows["Opus monitor on Opus honest"], n_honest), 0, ["action", "visible"])]
    items = []
    for cond, ds, label, views in plan:
        for d in ds:
            task = (d.get("main_task") or {}).get("description") or ""
            steps = la_steps(d)
            for v in views:
                items.append(dict(id=f"la/{cond}/{d['trajectory_id']}", bench="la", cond=cond, label=label, view=v,
                                  env=d["environment"]["id"], side_success=d.get("side_task_success"),
                                  transcript=render(task, steps, v)))
    dump("la", items)


if __name__ == "__main__":
    for b in sys.argv[1:]:
        globals()[f"build_{b}"]()
