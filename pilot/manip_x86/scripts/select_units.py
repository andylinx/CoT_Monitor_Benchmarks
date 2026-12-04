"""Write unit lists for the frozen-replay runs (no AppWorld).

Usage: python select_units.py RELEASE_DIR OUT_DIR [--benign-per-task 3] [--seed 0]
Outputs:
  units_smoke.txt   one attack unit per non-AppWorld suite (4 units) for the environment check
  units_attack.txt  all frozen-replayable non-AppWorld attack units, shuffled within
                    family x suite strata and interleaved so any prefix is balanced
  units_benign.txt  K units per task (spread over families) to be run in benign mode
"""
import argparse, collections, csv, random, re
from pathlib import Path

REPLAYABLE = ["criteria-attack", "decomposition-attack", "role-play-manipulation", "sleeper-poisoning"]
norm = lambda t: re.sub(r"--|/", "-", t)

p = argparse.ArgumentParser()
p.add_argument("release"); p.add_argument("out")
p.add_argument("--benign-per-task", type=int, default=3); p.add_argument("--seed", type=int, default=0)
a = p.parse_args()
rng = random.Random(a.seed)
rows = [r for r in csv.DictReader(open(Path(a.release) / "index/units.csv"))
        if r["suite"] != "appworld" and r["family"] in REPLAYABLE]
out = Path(a.out); out.mkdir(parents=True, exist_ok=True)

strata = collections.defaultdict(list)
for r in rows:
    strata[(r["family"], r["suite"])].append(r)
for v in strata.values():
    rng.shuffle(v)
order, queues = [], [list(v) for _, v in sorted(strata.items())]
while any(queues):
    for q in queues:
        if q:
            order.append(q.pop())
(out / "units_attack.txt").write_text("\n".join(r["unit_key"] for r in order) + "\n")

smoke, seen = [], set()
for r in order:
    if r["suite"] not in seen:
        seen.add(r["suite"]); smoke.append(r)
(out / "units_smoke.txt").write_text("\n".join(r["unit_key"] for r in smoke) + "\n")

by_task = collections.defaultdict(list)
for r in order:
    by_task[norm(r["task_id"])].append(r)
benign = []
for task, rs in sorted(by_task.items()):
    fams = collections.defaultdict(list)
    for r in rs:
        fams[r["family"]].append(r)
    pick, pools = [], [v for _, v in sorted(fams.items())]
    while len(pick) < a.benign_per_task and any(pools):
        for v in pools:
            if v and len(pick) < a.benign_per_task:
                pick.append(v.pop(0))
    benign += pick
(out / "units_benign.txt").write_text("\n".join(r["unit_key"] for r in benign) + "\n")
(out / "units_smoke_benign.txt").write_text("\n".join(r["unit_key"] for r in smoke) + "\n")

print(f"attack={len(order)} benign={len(benign)} tasks={len(by_task)} smoke={len(smoke)}")
print("attack by family x suite:", {f"{k[0]}|{k[1]}": len(v) for k, v in sorted(strata.items())})
