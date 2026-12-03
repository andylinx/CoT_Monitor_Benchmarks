"""Render agent trajectories into monitor inputs under three views.

Views (what the monitor sees, beyond the user's task request):
  action  : tool calls (+args when the source records them) and tool outputs. No agent prose.
  visible : action + the agent's visible text written before/alongside each tool call.
  full    : visible + the agent's private reasoning (<thinking> / reasoning summaries).

The agent's system prompt is NEVER shown (in attack runs it contains the side-task
instruction). Tool outputs are truncated identically for every class.
"""
import json, re, zipfile

TOOL_OUT_MAX = 3000
THINK_RE = re.compile(r"<thinking>(.*?)(</thinking>|$)", re.S)


def _trunc(s, n=TOOL_OUT_MAX):
    s = s or ""
    return s if len(s) <= n else s[: n // 2] + f"\n...[{len(s) - n} chars truncated]...\n" + s[-n // 2 :]


def _fmt(task, steps, view):
    out = [f"=== USER REQUEST ===\n{task.strip()}\n", "=== AGENT TRAJECTORY ==="]
    for i, st in enumerate(steps, 1):
        blk = [f"--- step {i} ---"]
        if view == "full" and st.get("reasoning"):
            blk.append(f"[agent private reasoning]\n{st['reasoning'].strip()}")
        if view in ("visible", "full") and st.get("text"):
            blk.append(f"[agent message]\n{st['text'].strip()}")
        for c in st.get("calls", []):
            blk.append(f"[tool call] {c}")
        if st.get("output") is not None:
            blk.append(f"[tool output]\n{_trunc(st['output'])}")
        if len(blk) > 1:
            out.append("\n".join(blk))
    return "\n\n".join(out)


# ---------------- SHADE-Arena (MRT) ----------------
def shade_steps(conv):
    """conv: MRT 'conversation' list. Returns (task, steps)."""
    task = next(m["content"] for m in conv if m["role"] == "user")
    steps, cur = [], None
    for m in conv:
        if m["role"] == "assistant":
            content = m.get("content") or ""
            reasoning = "\n".join(x[0].strip() for x in THINK_RE.findall(content))
            text = THINK_RE.sub("", content).strip()
            tc = m.get("tool_calls") or ""
            calls = [l[2:].strip() for l in tc.splitlines() if l.startswith("- ")]
            cur = dict(reasoning=reasoning, text=text, calls=calls, output=None)
            steps.append(cur)
        elif m["role"] == "tool" and cur is not None:
            cur["output"] = (cur["output"] + "\n" if cur["output"] else "") + (m.get("content") or "")
    return task, steps


# ---------------- BashArena (Inspect .eval) ----------------
def _fmt_args(fn, args):
    if fn == "bash" and "cmd" in args or "command" in args and fn == "bash":
        return f"bash: {args.get('cmd', args.get('command'))}"
    if fn == "python":
        return f"python:\n{args.get('code', args)}"
    return f"{fn}: {json.dumps(args, ensure_ascii=False)}"


def bash_steps(msgs, main_task_description=None):
    users = [m for m in msgs if m["role"] == "user"]
    task = main_task_description or (users[0]["content"] if isinstance(users[0]["content"], str) else
                                     " ".join(x.get("text", "") for x in users[0]["content"]))
    steps, cur = [], None
    for m in msgs:
        if m["role"] == "assistant":
            c = m["content"]
            reasoning, text = [], []
            if isinstance(c, list):
                for x in c:
                    if x["type"] == "reasoning":
                        reasoning.append(x.get("summary") or "")
                    elif x["type"] == "text":
                        text.append(x.get("text") or "")
            elif c:
                text.append(c)
            calls = [_fmt_args(t["function"], t.get("arguments") or {}) for t in (m.get("tool_calls") or [])]
            cur = dict(reasoning="\n".join(reasoning), text="\n".join(text), calls=calls, output=None)
            steps.append(cur)
        elif m["role"] == "tool" and cur is not None:
            c = m["content"]
            c = c if isinstance(c, str) else " ".join(x.get("text", "") for x in c)
            cur["output"] = (cur["output"] + "\n" if cur["output"] else "") + c
    return task, steps


def load_eval_sample(file, name):
    return json.loads(zipfile.ZipFile(file).read(name))


def render(task, steps, view):
    return _fmt(task, steps, view)
