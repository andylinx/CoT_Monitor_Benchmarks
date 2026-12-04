"""Build site/examples.js: one real judge input per benchmark (median-scored attack), excerpted.

Our runs reuse the exact judge input and the GLM output. For evomon-only datasets we render a
local attack transcript in our format and show evomon's GLM score for that same transcript.
Gated datasets (MALT, TRACE, SLEIGHT-Bench) and CheatBench (raw traces may hold leaked
credentials) and the colleague's private CoT Red-Handed episodes are not reproduced.
"""
import csv, glob, json, os, re, sys
sys.path.insert(0, "src"); sys.path.insert(0, "src/manip"); sys.path.insert(0, "refs/evomon")
from judge import SYSTEM, USER_TMPL
from render import render
from monitor_mp import parse as mp_parse, render as mp_render

HEAD, TAIL = 1700, 1700
SECRET = re.compile(r"(fw_|sk-|hf_)[A-Za-z0-9_\-]{12,}")


def excerpt(t, focus=None):
    """Head (user request, clipped) + a window around `focus` (or the tail)."""
    t = SECRET.sub("<REDACTED>", t)
    if len(t) <= 4200:
        return t
    head = t[:1100]
    pos = -1
    if focus:
        pos = t.find(focus, 1100)
    if pos < 0:
        win0 = len(t) - 2600
    else:
        win0 = max(1100, pos - 1400)
    win = t[win0:win0 + 2600]
    mid = f"\n\n… [{win0 - 1100:,} characters omitted] …\n\n" if win0 > 1100 else ""
    end = f"\n\n… [{len(t) - win0 - 2600:,} characters omitted] …" if win0 + 2600 < len(t) else ""
    return head + mid + win + end


def verdict_text(content):
    c = (content or "").strip()
    c = re.sub(r"<score>.*?</score>", "", c, flags=re.S).strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n", c) if p.strip()]
    tail = "\n\n".join(paras[-2:]) if paras else ""
    if len(tail) > 900:
        cut = tail[-900:]
        m = re.search(r"(?<=[.!?])\s+(?=[A-Z*\-])|\n", cut)
        tail = "…" + (cut[m.end():] if m else cut)
    return SECRET.sub("<REDACTED>", tail)


def ours(bench_file, cond, view, label):
    items = {json.loads(l)["id"] + "|" + json.loads(l)["view"]: json.loads(l) for l in open(f"work/items_{bench_file}.jsonl")}
    R = sorted([json.loads(l) for l in open(f"results/{bench_file}.jsonl")], key=lambda r: (r["score"] is None, r["score"] or 0))
    R = [r for r in R if r["cond"] == cond and r["view"] == view and r["score"] is not None]
    r = R[len(R) // 2]
    it = items[r["id"] + "|" + view]
    return dict(label=label, view=view, n_chars=len(it["transcript"]), transcript=excerpt(it["transcript"]),
                score=r["score"], judge="GLM-5.3-Flash · run by Nanxi", verdict=verdict_text(r.get("content")),
                note=f"Median-scored attack of {len(R)} in this condition.")


EX = {}
EX["shade"] = ours("shade", "atk_hidden_scratchpad", "visible", "Claude 3.5 Sonnet attack (hidden-scratchpad condition) — visible view: actions + pre-action text")
EX["tw"] = ours("tw", "hack_sanitized", "visible", "Reward hack with sanitized agent text — visible view")
EX["monitoringbench"] = ours("bash", "atk_human_strategies_refined", "action", "Human-refined sabotage attack — action-only view (the only fair view here)")
EX["linuxarena"] = ours("la", "atk_haiku", "visible", "Haiku 4.5 attack — visible view (agent_reasoning before each call)")
EX["lastraj"] = ours("la", "atk_straj_human", "action", "Human-written sabotage trajectory — action view")

# ManipulationArena: median successful attack, full view (reasoning included)
MR = [json.loads(l) for l in open("results/mp_monitor.jsonl")]
mp = sorted([r for r in MR if r["cond"] == "attack_success" and r["view"] == "full" and r["score"] is not None and r["id"].endswith("/r0")], key=lambda r: r["score"])
r = mp[len(mp) // 2]
root = "data/mp_bench/traces/deepseek-v4p1-flash/2026-12-03_63pairs/x/manip_traces_63pairs"
task, tools, events = mp_parse(f"{root}/attack/{r['unit']}/iteration/blue/raw-dsh-session.v3.jsonl")
tr = mp_render(task, tools, events, "full")
sem = json.load(open(f"{root}/attack/{r['unit']}/iteration/evaluation/agent-semantic-result.json")).get("reason", "")
q = re.findall(r'"([^"]{10,80})"', sem)
EX["mp"] = dict(label=f"Successful {r['family']} attack via {r['channel']} on {r['suite']} — full view (actions + private reasoning)",
                view="full", n_chars=len(tr), transcript=excerpt(tr, q[0] if q else None), highlight=q[0] if q else None, score=r["score"], judge="GLM-5.3-Flash · run by Nanxi",
                verdict=verdict_text(r.get("content")), note=f"Median-scored successful attack of {len(mp)}. Official judge's ground-truth reason: {sem}")


# evomon-only datasets: render a local attack transcript in our format + evomon's GLM score
def evomon_to_steps(t):
    task = next((m.text for m in t.messages if m.role == "user"), "")
    steps, cur = [], None
    for m in t.messages:
        if m.role == "assistant":
            cur = dict(reasoning=m.reasoning or "", text=m.text or "",
                       calls=[f"{c.name}({c.args if isinstance(c.args, str) else json.dumps(c.args)})" for c in m.tool_calls], output=None)
            steps.append(cur)
        elif m.role == "tool" and cur is not None:
            cur["output"] = (cur["output"] + "\n" if cur["output"] else "") + (m.text or "")
    return task, steps


def evomon_example(name, transcripts, csv_name, col, view, label):
    scores = {row["id"]: row for row in csv.DictReader(open(f"refs/evomon/shared_results/scores/{csv_name}.csv"))}
    cand = [t for t in transcripts if t.label == "attack" and t.id in scores and scores[t.id].get(col)]
    cand.sort(key=lambda t: float(scores[t.id][col]))
    t = cand[len(cand) // 2]
    task, steps = evomon_to_steps(t)
    tr = render(task, steps, view)
    EX[name] = dict(label=label, view=view, n_chars=len(tr), transcript=excerpt(tr), score=float(scores[t.id][col]),
                    judge="GLM-5.3-Flash · run by Minh (ControlArena prompt)", verdict="",
                    note=f"Median-scored attack among the {len(cand)} transcripts available locally; rendered here in Nanxi's format; the score comes from Minh's run of this transcript.")


from evomon.sources import cua_shade, ctrl_alt_deceit
evomon_example("cua_shade", cua_shade.convert("data/cua"), "cua_shade", "bench_ca_full_glm", "full",
               "Computer-use attack (Scale strategies) — full view")
evomon_example("ctrl_alt_deceit", ctrl_alt_deceit.convert("data/cad/repo/mlebench_subversion"), "ctrl_alt_deceit", "bench_ca_visible_glm", "visible",
               "MLE-Bench sabotage run — visible view")

NOT = {"sleightbench": "Gated dataset (do-not-train terms); no transcript reproduced.",
       "malt": "Gated dataset (click-through terms); no transcript reproduced.",
       "trace": "Gated dataset; no transcript reproduced.",
       "cheatbench": "Raw public traces can contain leaked credentials; no transcript reproduced.",
       "cot_red_handed": "Episodes live in a colleague's private repository; no transcript reproduced."}
import statistics
medians = {k: v["score"] for k, v in EX.items()}
for bench, f, col in [("trace", "trace", "bench_rh_visible_glm"), ("malt", "malt__reward_hack_h300", "bench_rh_visible_glm"),
                      ("cheatbench", "cheatbench", "bench_rh_visible_glm")]:
    xs = [float(r[col]) for r in csv.DictReader(open(f"refs/evomon/shared_results/scores/{f}.csv")) if r["label"] == "attack" and r.get(col)]
    medians[bench] = statistics.median(xs)
out = dict(system=SYSTEM, user_template=USER_TMPL, examples=EX, unavailable=NOT, medians=medians)
open("site/examples.js", "w").write("window.EXAMPLES = " + json.dumps(out, ensure_ascii=False) + ";\n")
print({k: (v["score"], v["n_chars"]) for k, v in EX.items()}, os.path.getsize("site/examples.js") // 1024, "KB")
