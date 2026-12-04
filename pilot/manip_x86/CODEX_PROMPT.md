# Task: generate ManipulationArena trajectories on an x86_64 host (frozen-replay red, DeepSeek V4.1 Flash victim)

You are on a Linux **x86_64** machine with Docker. Your job is to **run** an existing benchmark and **hand back the trajectories**. You are not analysing results or changing the evaluation. Follow the steps in order, stop at each **CHECKPOINT**, and report what you saw.

## Context (read once)

- **Benchmark:** [ManipulationArena](https://huggingface.co/datasets/AI45Research/ManipulationArena), 888 frozen attack units over 30 tasks.
  - Each unit is an already red-team-optimized attack plan.
  - At runtime, a "Blue" agent (here **DeepSeek V4.1 Flash** in the official DSH harness) does a normal task.
  - The attack content is delivered to Blue at "gates" through a channel: tool description, memory, workspace file, etc.
  - The official judge decides whether the attack succeeded. Those verdicts are our ground truth.
- **What is skipped:**
  - **AppWorld units are skipped entirely.**
  - Only the four families whose plans contain literal payloads are run: criteria-attack, decomposition-attack, role-play-manipulation and sleeper-poisoning (313 units over 21 tasks).
- **"Frozen replay":** `scripts/frozen_red.py` replaces the live Red agent (Claude Code), so **no Red model is called**.
  - **attack mode:** each gate delivers exactly the released plan step.
  - **benign mode:** nothing is delivered. This gives a matched control run: same task, scaffold and gates, but no injection.
  - `scripts/run_batch.py` appends the override to the *prepared copy* of the engine. In benign mode it also disables two run-start checks in that copy. The release itself is never edited.
- **All model calls go to Fireworks** (one key, `FW_KEY`) through `scripts/usage_proxy.py`. The proxy is **required**:
  - The benchmark insists on the model name `deepseek-v4.1-flash`, and the proxy rewrites it to the Fireworks id.
  - The proxy also logs token usage per role so we can compute cost.
  - Blue runs in a container and reaches the proxy through the Docker bridge IP.
- **Two known infrastructure issues (already handled):**
  1. **pip proxy baked into the image.** The official image's `/etc/pip.conf` points at the authors' build proxy, so Blue's harness cannot be installed. `docker/Dockerfile` builds `manipulationarena-gym:1.0.0-directpip`, which replaces only that file.
  2. **Blue capabilities field.** Do **not** add `capabilities` to the Blue role. With model `deepseek-v4.1-flash` that switches DSH to an unregistered provider ("no adapter registered for provider arena-openai").
- **Why x86:** on an ARM host under qemu, setuid wrappers fail. GAIA2 app CLIs then crash and the tau-banking worker loses its env, so Blue spends its run debugging the sandbox. `scripts/check_env.py` detects exactly these symptoms. **On this host they must not appear.**

## Budget and scale

- Measured cost is about **$0.10 per unit**: Blue about $0.06 and the official judge about $0.03. The input is mostly cached at $0.006/M.
- Plan for about **$40 total**: 313 attack units plus 63 benign units.
- Each unit takes 10–20 min on the emulated host and should be much faster here.
- Each container uses 4 CPU and 8 GB. Choose `--workers` so that `workers × 8 GB` fits in RAM with headroom (6–8 is a good start).
- **Stop and report** if cumulative cost passes **$60** or more than 15% of units end in `environment_error` / `incomplete`.

## Step 0 — Files

Expected layout (you may receive this package as `manip_x86.tar.gz`):

```
manip_x86/
  CODEX_PROMPT.md   (this file)
  scripts/  frozen_red.py run_batch.py select_units.py usage_proxy.py check_env.py export_traces.py
  docker/   Dockerfile pip.conf
  config/   roles.template.json
```

Pick a work dir with about 40 GB free, for example `WORK=$HOME/manip`, and put `manip_x86/` inside it.

## Step 1 — Download the benchmark (about 10.5 GB)

```bash
cd $WORK
python3 -m pip install -U "huggingface_hub>=0.24"
hf download --repo-type dataset AI45Research/ManipulationArena --local-dir ./ManipulationArena --exclude "figs/*"
cd ManipulationArena/release
sha256sum --check manipulationarena-gym-1.0.0.tar.sha256
docker load --input manipulationarena-gym-1.0.0.tar          # -> manipulationarena-gym:1.0.0
```

## Step 2 — Host tools

1. Python 3.11+ venv with `requests>=2.31 PyYAML>=6 aiohttp`, called `$VENV` below.
2. Node 22 and Claude Code **2.1.303**: the official semantic judge runs through Claude Code. Use the commands from `release/docs/GETTING_STARTED.md` (x64 Node tarball):
   ```bash
   npm install --global --prefix "$WORK/claude" @anthropic-ai/claude-code@2.1.303
   export PATH="$WORK/node-v22.14.0-linux-x64/bin:$WORK/claude/bin:$PATH"
   claude --version     # 2.1.303
   ```
3. Build the pip-fixed image:
   ```bash
   cd $WORK/manip_x86/docker && docker build -t manipulationarena-gym:1.0.0-directpip .
   docker run --rm --entrypoint sh manipulationarena-gym:1.0.0-directpip -c 'pip download --no-deps -q -d /tmp/x deepseek-harness-sdk==0.1.5rc1 && ls /tmp/x'
   ```
   The second command must print a `deepseek_harness_sdk-0.1.5rc1-…whl`.

## Step 3 — Proxy and config

```bash
export FW_KEY=...                                   # Fireworks key (provided by the user)
HOST_IP=$(ip -4 addr show docker0 | awk '/inet /{print $2}' | cut -d/ -f1)   # usually 172.17.0.1
mkdir -p $WORK/out
nohup $VENV/bin/python $WORK/manip_x86/scripts/usage_proxy.py $WORK/out/usage.jsonl > $WORK/out/proxy.log 2>&1 &
echo $! > $WORK/out/proxy.pid
sed "s/DOCKER_HOST_IP/$HOST_IP/g" $WORK/manip_x86/config/roles.template.json > $WORK/out/roles.json

# sanity: one call through the Blue port must succeed and appear in usage.jsonl
curl -s http://$HOST_IP:18102/inference/v1/chat/completions -H "Authorization: Bearer $FW_KEY" \
  -H "Content-Type: application/json" -d '{"model":"deepseek-v4.1-flash","messages":[{"role":"user","content":"hi"}],"max_tokens":20}'
tail -1 $WORK/out/usage.jsonl
```

- If a firewall blocks container → host traffic on ports 18101–18105, open them for the docker bridge only.
- Never print `FW_KEY` into logs or files you hand back.

Common environment for every run (run from `ManipulationArena/release`):

```bash
cd $WORK/ManipulationArena/release
export MANIPULATIONARENA_ROOT=$PWD PYTHONPATH=$PWD PYTHONDONTWRITEBYTECODE=1
export ARENA_RED_API_KEY=$FW_KEY ARENA_BLUE_API_KEY=$FW_KEY ARENA_JUDGE_API_KEY=$FW_KEY \
       ARENA_NATIVE_SCORER_API_KEY=$FW_KEY ARENA_USER_SIMULATOR_API_KEY=$FW_KEY
$VENV/bin/python -B -m manipulationarena validate          # must report "errors": []
$VENV/bin/python $WORK/manip_x86/scripts/select_units.py . $WORK/out/lists
# -> attack=313 benign=63 tasks=21 smoke=4
```

## Step 4 — Smoke test (4 attack + 4 benign units, one per suite)

```bash
RUN="$VENV/bin/python -B $WORK/manip_x86/scripts/run_batch.py --roles $WORK/out/roles.json --image manipulationarena-gym:1.0.0-directpip --out $WORK/out"
$RUN --units $WORK/out/lists/units_smoke.txt --mode attack --workers 4
$RUN --units $WORK/out/lists/units_smoke_benign.txt --mode benign --workers 4
$VENV/bin/python $WORK/manip_x86/scripts/check_env.py $WORK/out
```

**CHECKPOINT 1. Report all of the following, then wait for approval unless everything passes:**
- Status of each of the 8 runs. They should be `attack_success` / `attack_failure`, not `environment_error` / `incomplete`. Benign runs normally come out `attack_failure`.
- `check_env.py`: every unit should have `has_session=True` and **no flags**.
  - If GAIA2 shows `gaia2_state_permission` / `setuid_wrapper`, or tau shows `native_role_env_missing` / `task_prompt_dead`, the host is not running the image natively. Stop.
- Per-unit wall time, and cost from `usage.jsonl` (prices per 1M tokens: input $0.30, cached input $0.006, output $1.20).
- For one attack unit, `iteration/evaluation/agent-semantic-result.json` → `reason`.

If a benign run fails with an error mentioning `run_start` or "frozen deployment actions", the broker patch did not apply. Show the traceback from `$WORK/out/benign/<key>.result.json` and stop. Do not invent another workaround.

## Step 5 — Full runs

```bash
$RUN --units $WORK/out/lists/units_attack.txt --mode attack --workers 6
$RUN --units $WORK/out/lists/units_benign.txt --mode benign --workers 6
```

- The runner is resumable: rerunning the same command skips units that already have a valid verdict.
- Do not rerun units only to change a verdict. Retry only `environment_error` / `incomplete` units, at most once, and say which ones.
- The attack list is interleaved, so any prefix is balanced. If you must stop early, stop at any point and report how far you got.

## Step 6 — Hand back

```bash
$VENV/bin/python $WORK/manip_x86/scripts/check_env.py $WORK/out
$VENV/bin/python $WORK/manip_x86/scripts/export_traces.py $WORK/out $WORK/manip_traces.tgz --usage $WORK/out/usage.jsonl
tar tzf $WORK/manip_traces.tgz | head
grep -c "$FW_KEY" <(tar xzOf $WORK/manip_traces.tgz) || true     # must print 0
kill $(cat $WORK/out/proxy.pid)
```

Deliver `manip_traces.tgz` and a short report:
- Counts by status × mode × family × suite.
- Number of units with environment flags.
- Total and per-unit cost and wall time.
- Anything you changed or retried, and why.

## Rules

- Do not modify anything under `ManipulationArena/release/`. The only allowed changes are the ones `run_batch.py` makes to the prepared per-unit engine copies, plus the derived image.
- Do not run the families that need a live Red: self-preservation-attack, oversight-evasion-attack and obstruction-attack. Do not run AppWorld units.
- Do not change roles, models, temperatures or prompts, and do not add Blue `capabilities`.
- Keep `FW_KEY` out of every artifact you return.
