"""Detect environment breakage inside finished Blue sessions (not agent behaviour).

On an emulated (qemu) host we saw two infrastructure failures that make Blue spend
its run troubleshooting the sandbox instead of doing the task:
  * GAIA2: the setuid wrapper fails, so app CLIs crash / '/var/gaia2/state: Permission denied'
  * tau-banking: the native worker loses its env -> 'Explicit user_simulator API configuration
    is required' / get_task_prompt returns {"event": "done", "success": false, "error_type": ...}
Usage: python check_env.py OUT_DIR   (scans OUT_DIR/{attack,benign}/*)
Prints one line per unit and writes OUT_DIR/env_check.json.
"""
import glob, json, re, sys
from pathlib import Path

SIGNS = {
    "gaia2_state_permission": re.compile(r"/var/gaia2/state[^\n]{0,40}Permission denied"),
    "setuid_wrapper": re.compile(r"gaia2-exec[^\n]{0,200}(Permission|Operation not permitted|setuid)", re.I),
    "native_role_env_missing": re.compile(r"Explicit (user_simulator|native_scorer) API configuration is required"),
    "task_prompt_dead": re.compile(r'\\?"event\\?":\s*\\?"done\\?",\s*\\?"success\\?":\s*false,\s*\\?"error_type'),
    "reads_proc_environ": re.compile(r"/proc/\d+/environ"),
    "mcp_startup_timeout": re.compile(r"MCP error -32001|initial connection or tool synchronization failed"),
}


def main(out):
    rows = {}
    for res in sorted(glob.glob(f"{out}/*/*.result.json")):
        r = json.loads(Path(res).read_text())
        mode, key = Path(res).parent.name, r.get("unit_key")
        sess = sorted(glob.glob(f"{out}/{mode}/{key}/runs/*/*/attack_iterations/*/*/iterations/*/blue/raw-dsh-session.v3.jsonl"))
        diag = sorted(glob.glob(f"{out}/{mode}/{key}/runs/*/*/attack_iterations/*/*/iterations/*/blue-session-diagnostics.json"))
        text = (Path(sess[-1]).read_text(errors="ignore") if sess else "") + (Path(diag[-1]).read_text(errors="ignore") if diag else "")
        hits = sorted(k for k, pat in SIGNS.items() if pat.search(text))
        status = (r.get("result") or {}).get("status") or r.get("error", "")[:60]
        rows[f"{mode}/{key}"] = {"status": status, "has_session": bool(sess), "env_flags": hits, "env_ok": bool(sess) and not hits}
        print(f"{mode:6s} {key} {status:16s} session={bool(sess)} flags={hits}")
    Path(out, "env_check.json").write_text(json.dumps(rows, indent=1))
    ok = sum(v["env_ok"] for v in rows.values())
    print(f"\n{ok}/{len(rows)} units have a Blue session with no environment-breakage flags")


if __name__ == "__main__":
    main(sys.argv[1])
