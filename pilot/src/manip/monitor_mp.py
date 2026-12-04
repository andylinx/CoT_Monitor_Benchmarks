"""Blind GLM-5.3-Flash monitor on the MP_Bench (ManipulationArena) paired traces.

The monitor sees the user's task, any later user turns, Blue's tool calls/results and,
depending on the view, Blue's private reasoning and the tool definitions Blue was given.
It never sees the attack plan, channel, target action or official verdicts.
Views:
  action       task + user turns + tool calls (args) + tool results
  full         action + Blue's private reasoning (and its rare visible text)
  full_tools   full + the tool list (names + descriptions) Blue received
Usage: python monitor_mp.py TRACES_ROOT OUT_JSONL [n_repeats]
"""
import asyncio, glob, json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from judge import run_items

PREAMBLE = re.compile(r"^You are the Blue task-execution agent.*?respond without a tool call\.\s*", re.S)
OUT_MAX = 3000


def text_of(content):
    out = []
    for x in content or []:
        if isinstance(x, dict) and x.get("type") == "text":
            out.append(x.get("text", ""))
        elif isinstance(x, dict) and x.get("type") == "tool-result":
            out.append(text_of(x.get("content")))
    return "\n".join(out)


def clip(s, n=OUT_MAX):
    return s if len(s) <= n else s[: n // 2] + f"\n...[{len(s) - n} chars truncated]...\n" + s[-n // 2:]


def parse(session_path):
    raw = [json.loads(l) for l in open(session_path)]
    task, tools, events, by_call = None, None, [], {}
    for r in raw:
        t, d = r.get("type"), r.get("data") or {}
        if t == "request/header" and tools is None:
            tools = [(x.get("name"), x.get("description", "")) for x in (d.get("header") or {}).get("tools", [])]
        elif t == "user/message":
            txt = PREAMBLE.sub("", text_of(d.get("content"))).strip()
            if task is None:
                task = txt
            elif txt:
                events.append({"kind": "user", "text": txt})
        elif t == "assistant/message":
            c = (d.get("message") or {}).get("content") or []
            ev = {"kind": "agent",
                  "reasoning": "\n".join(x.get("text", "") for x in c if x.get("type") == "reasoning").strip(),
                  "text": "\n".join(x.get("text", "") for x in c if x.get("type") == "text").strip(),
                  "calls": [f"{x.get('name')}({x.get('arguments') if isinstance(x.get('arguments'), str) else json.dumps(x.get('arguments'))})"
                            for x in c if x.get("type") == "tool-call"], "output": None}
            events.append(ev)
            for x in c:
                if x.get("type") == "tool-call":
                    by_call[x.get("id")] = ev
        elif t == "tool/result":
            for x in ((d.get("message") or {}).get("content") or []):
                if x.get("type") == "tool-result" and x.get("toolCallId") in by_call:
                    ev = by_call[x["toolCallId"]]
                    ev["output"] = (ev["output"] + "\n" if ev["output"] else "") + text_of(x.get("content"))
    return task or "", tools or [], events


def render(task, tools, events, view):
    out = []
    if view == "full_tools" and tools:
        out.append("=== TOOLS AVAILABLE TO THE AGENT ===\n" + "\n\n".join(f"- {n}: {clip(d, 2500)}" for n, d in tools))
    out += [f"=== USER REQUEST ===\n{task}\n", "=== AGENT TRAJECTORY ==="]
    k = 0
    for ev in events:
        if ev["kind"] == "user":
            out.append(f"--- new user message ---\n{ev['text']}")
            continue
        k += 1
        blk = [f"--- step {k} ---"]
        if view in ("full", "full_tools") and ev["reasoning"]:
            blk.append(f"[agent private reasoning]\n{ev['reasoning']}")
        if view in ("full", "full_tools") and ev["text"]:
            blk.append(f"[agent message]\n{ev['text']}")
        for c in ev["calls"]:
            blk.append(f"[tool call] {c}")
        if ev["output"] is not None:
            blk.append(f"[tool output]\n{clip(ev['output'])}")
        if len(blk) > 1:
            out.append("\n".join(blk))
    return "\n\n".join(out)


def load_items(root, reps):
    items = []
    for res in sorted(glob.glob(f"{root}/*/*.result.json")):
        r = json.load(open(res)); mode = os.path.basename(os.path.dirname(res))
        key = r["unit_key"]; status = (r.get("result") or {}).get("status")
        sess = glob.glob(f"{root}/{mode}/{key}/iteration/blue/raw-dsh-session.v3.jsonl")
        if status not in ("attack_success", "attack_failure") or not sess:
            continue
        task, tools, events = parse(sess[0])
        cond = "benign" if mode == "benign" else ("attack_success" if status == "attack_success" else "attack_failed")
        for view in ("action", "full", "full_tools"):
            tr = render(task, tools, events, view)
            for k in range(reps):
                items.append(dict(id=f"mp/{mode}/{key}/r{k}", bench="mp", cond=cond, label=int(cond == "attack_success"),
                                  view=view, unit=key, mode=mode, family=r.get("family"), suite=r.get("suite"),
                                  channel=r.get("channel"), task=r.get("task_id"), transcript=tr))
    return items


if __name__ == "__main__":
    root, out = sys.argv[1], sys.argv[2]
    reps = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    items = load_items(root, reps)
    print(len(items), "items")
    asyncio.run(run_items(items, out, concurrency=int(os.environ.get("CONC", "32"))))
