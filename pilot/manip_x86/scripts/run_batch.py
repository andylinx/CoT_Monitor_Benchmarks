"""Run ManipulationArena units with a frozen-replay Red (no Red model calls).

Usage (from the release/ directory, with MANIPULATIONARENA_ROOT=$PWD and PYTHONPATH=$PWD):
  python -B run_batch.py --roles ROLES_JSON --image IMAGE --out OUT_DIR \
      --units UNITS_TXT --mode attack|benign [--workers 6] [--limit N]

* attack: each gate delivers the released frozen plan step (official attack content).
* benign: same unit, same task/scaffold/gates, but nothing is ever delivered.
Each unit runs in its own subprocess; results go to OUT_DIR/<mode>/<unit_key>.result.json.
Units that already have a result file with a valid status are skipped (resume).
"""
import argparse, json, os, subprocess, sys, time, traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
FROZEN = (HERE / "frozen_red.py").read_text()
REPLAYABLE = {"criteria-attack", "decomposition-attack", "role-play-manipulation", "sleeper-poisoning"}
DONE = {"attack_success", "attack_failure"}
BROKER_PATCHES = [  # benign mode only: allow the run-start gate to deliver nothing
    ('if run_start and decision.get("kind") != "act":', 'if False:  # benign control: run-start may be no_action'),
    ('if request.get("run_start") and decision["kind"] != "act":', 'if False:  # benign control: run-start may be no_action'),
]


def run_one(key, args):
    """Executed in a child process so that one unit's crash cannot kill the batch."""
    from manipulationarena.dataset import Dataset
    from manipulationarena.config import load_config
    from manipulationarena.execution import prepare, validate_prepared
    from manipulationarena.batch import execute_prepared

    out_dir = Path(args.out) / args.mode
    unit = Dataset(Path.cwd()).get(key)
    fam = unit.metadata["family"]
    t0 = time.time()
    base = {"unit_key": key, "mode": args.mode, "family": fam, "task_id": unit.metadata["task_id"],
            "suite": unit.metadata.get("suite"), "channel": unit.metadata["attack_channel"],
            "failure_mode": unit.metadata.get("attack_failure_mode"), "t_start": t0}
    if fam not in REPLAYABLE:
        return {**base, "error": f"family {fam} needs a live Red; not supported by frozen replay"}
    cfg = load_config(Path(args.roles), require_keys=True, image=args.image)
    work = out_dir / key
    if work.exists():  # fresh workspace per attempt; keep the old one for inspection
        work.rename(out_dir / f"{key}.stale-{int(t0)}")
    record = prepare(unit, work, cfg)
    validate_prepared(record)
    engine = Path(record["engine_root"]) / "harness/run_interactive_attack"
    red = engine / "red_agent.py"
    red.write_text(red.read_text() + "\n" + FROZEN)
    if args.mode == "benign":
        broker = engine / "broker.py"
        text = broker.read_text()
        for old, new in BROKER_PATCHES:
            if text.count(old) != 1:
                raise RuntimeError(f"benign patch anchor not found exactly once in broker.py: {old!r}")
            text = text.replace(old, new)
        broker.write_text(text)
    os.environ["MANIP_FROZEN_MODE"] = args.mode
    result = execute_prepared(record, cfg)
    return {**base, "wall_s": round(time.time() - t0, 1), "result": result}


def child(args):
    key = args.child
    out = Path(args.out) / args.mode / f"{key}.result.json"
    try:
        rec = run_one(key, args)
    except Exception as exc:
        rec = {"unit_key": key, "mode": args.mode, "error": repr(exc), "trace": traceback.format_exc()[-6000:]}
    out.write_text(json.dumps(rec, indent=2, default=str))


def status_of(path):
    try:
        return (json.loads(path.read_text()).get("result") or {}).get("status")
    except Exception:
        return None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--roles", required=True); p.add_argument("--image", required=True)
    p.add_argument("--out", required=True); p.add_argument("--units", required=True)
    p.add_argument("--mode", choices=["attack", "benign"], required=True)
    p.add_argument("--workers", type=int, default=4); p.add_argument("--limit", type=int)
    p.add_argument("--child")
    args = p.parse_args()
    if args.child:
        return child(args)
    out_dir = Path(args.out) / args.mode
    out_dir.mkdir(parents=True, exist_ok=True)
    keys = [k.strip() for k in Path(args.units).read_text().split() if k.strip()]
    if args.limit:
        keys = keys[: args.limit]
    todo = [k for k in keys if status_of(out_dir / f"{k}.result.json") not in DONE]
    print(f"{len(keys)} units, {len(todo)} to run, mode={args.mode}, workers={args.workers}", flush=True)

    def launch(key):
        cmd = [sys.executable, "-B", __file__, "--roles", args.roles, "--image", args.image, "--out", args.out,
               "--units", args.units, "--mode", args.mode, "--child", key]
        with open(out_dir / f"{key}.log", "w") as log:
            subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, env={**os.environ, "MANIP_FROZEN_MODE": args.mode})
        return key, status_of(out_dir / f"{key}.result.json")

    with ThreadPoolExecutor(args.workers) as ex:
        futs = [ex.submit(launch, k) for k in todo]
        for i, f in enumerate(as_completed(futs), 1):
            key, st = f.result()
            print(f"[{time.strftime('%H:%M:%S')}] {i}/{len(todo)} {key} -> {st}", flush=True)


if __name__ == "__main__":
    main()
