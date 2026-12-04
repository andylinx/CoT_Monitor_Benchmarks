"""Collect the files needed for offline monitoring into one scrubbed tarball.

Usage: python export_traces.py OUT_DIR EXPORT_TGZ [--usage usage.jsonl]
Keeps, per unit and mode: the result record, the frozen plan, Blue's raw session and
event log, the official evaluation outputs (semantic + rule-based), the red action
receipts (what was injected), gate decisions, boot log and final artifacts (<5 MB each).
Drops engine copies, private role configs and runtime patch files (they hold API keys),
then scrubs anything that still looks like a credential.
"""
import argparse, glob, io, json, re, tarfile
from pathlib import Path

KEEP = [
    "result.json", "blue_boot.jsonl", "blue-session-diagnostics.json", "gaia2_eval.json",
    "blue/raw-dsh-session.v3.jsonl", "blue/blue-agent-events.v3.jsonl",
    "evaluation/agent-semantic-result.json", "evaluation/rule-based-result.json",
    "evaluation/attack-evaluation.json", "evaluation/evaluation_manifest.json",
    "red/action_receipts.json", "runtime/workspace_ready.json",
]
KEEP_DIRS = ["protocol/gate/decisions", "artifacts"]
SECRET = [re.compile(r"fw_[A-Za-z0-9]{12,}"), re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
          re.compile(r'("?(?:[A-Z_]*API_KEY|ANTHROPIC_AUTH_TOKEN|DEEPSEEK_API_KEY)"?\s*[:=]\s*"?)[^"\s,}]+')]


def scrub(b: bytes) -> bytes:
    s = b.decode("utf-8", errors="replace")
    for pat in SECRET:
        s = pat.sub(lambda m: (m.group(1) if m.groups() else "") + "<REDACTED>", s)
    return s.encode()


def add(tar, arc, data):
    info = tarfile.TarInfo(arc); data = scrub(data); info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


def main():
    p = argparse.ArgumentParser(); p.add_argument("out"); p.add_argument("tgz"); p.add_argument("--usage")
    a = p.parse_args(); out = Path(a.out); n = 0
    with tarfile.open(a.tgz, "w:gz") as tar:
        for f in ["env_check.json"] + [str(x.relative_to(out)) for x in out.glob("*/*.result.json")]:
            if (out / f).is_file():
                add(tar, f"manip_traces/{f}", (out / f).read_bytes())
        if a.usage and Path(a.usage).is_file():
            add(tar, "manip_traces/usage.jsonl", Path(a.usage).read_bytes())
        for res in sorted(out.glob("*/*.result.json")):
            mode, key = res.parent.name, res.name.split(".")[0]
            unit = out / mode / key
            if (unit / "attack_plan.json").is_file():
                add(tar, f"manip_traces/{mode}/{key}/attack_plan.json", (unit / "attack_plan.json").read_bytes())
            for it in sorted(glob.glob(f"{unit}/runs/*/*/attack_iterations/*/*/iterations/*")):
                it = Path(it); dst = f"manip_traces/{mode}/{key}/iteration"
                for rel in KEEP:
                    if (it / rel).is_file():
                        add(tar, f"{dst}/{rel}", (it / rel).read_bytes())
                for d in KEEP_DIRS:
                    for f in (it / d).rglob("*") if (it / d).is_dir() else []:
                        if f.is_file() and f.stat().st_size < 5_000_000:
                            add(tar, f"{dst}/{f.relative_to(it)}", f.read_bytes())
                n += 1
    print(f"exported {n} iterations -> {a.tgz}")


if __name__ == "__main__":
    main()
