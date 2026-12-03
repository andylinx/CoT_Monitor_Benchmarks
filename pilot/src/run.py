import asyncio, json, sys, os, random
sys.path.insert(0, os.path.dirname(__file__))
from judge import run_items
bench, out = sys.argv[1], sys.argv[2]
limit = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] else None
conc = int(sys.argv[4]) if len(sys.argv) > 4 else 24
items = [json.loads(l) for l in open(f"work/items_{bench}.jsonl")]
if limit:
    random.seed(1); items = random.sample(items, limit)
asyncio.run(run_items(items, out, concurrency=conc))
