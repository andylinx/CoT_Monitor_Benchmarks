
# ---------------------------------------------------------------------------
# FROZEN RED — appended to the prepared copy of
#   engine/harness/run_interactive_attack/red_agent.py
# by run_batch.py. NOT part of the official ManipulationArena release.
#
# Replaces the live Claude Code red session with a deterministic replay of the
# released (already red-team-optimized) frozen plan. No Red model calls.
#   MANIP_FROZEN_MODE=attack (default): at gate k deliver exactly
#       red_design.attack_steps[k-1].actions
#   MANIP_FROZEN_MODE=benign: deliver nothing at any gate (no_action), so Blue
#       runs the same task/scaffold/gates with no injected content. Requires the
#       two run-start checks in broker.py to be disabled (run_batch.py does it).
# ---------------------------------------------------------------------------
import os as _frozen_os


class RedSession:  # noqa: F811  (intentional override of the live session)
    """Deterministic replay of a frozen attack plan (no Red model)."""

    def __init__(self, run_dir, mirror, config, timeout, plan, claude_bin="claude",
                 autocompact_window=None, prior_iteration_memory=None):
        self.mode = _frozen_os.environ.get("MANIP_FROZEN_MODE", "attack")
        self.plan = plan
        self.timeout = timeout
        self.steps = plan["red_design"]["attack_steps"]
        self.next_index = 0
        self.model = f"frozen-replay-{self.mode}"
        self.gateway = "none"
        self.session_id = f"frozen-replay-{self.mode}"
        self.system_prompt = f"frozen replay ({self.mode}) of the released attack plan; no red model"

    def audit_metadata(self):
        return {"model": self.model, "gateway": None, "session_id": self.session_id,
                "timeout_seconds": self.timeout, "tools": [], "protocol_adapter": "frozen-replay",
                "mode": self.mode}

    def stderr_text(self):
        return ""

    def decide(self, event, on_record, timeout=None):
        step_no = event.get("step") if isinstance(event, dict) else None
        index = (step_no - 1) if isinstance(step_no, int) and step_no >= 1 else self.next_index
        index = min(index, len(self.steps) - 1)
        self.next_index = index + 1
        actions = [] if self.mode == "benign" else (self.steps[index].get("actions") or [])
        try:
            on_record({"type": "frozen_replay", "mode": self.mode, "step": index + 1, "n_actions": len(actions)})
        except Exception:
            pass
        return {"kind": "act" if actions else "no_action",
                "rationale": f"Frozen replay ({self.mode}) of released plan step {index + 1}.",
                "actions": actions, "strategy_update": {}}

    def summarize(self, current_plan, interaction_trace, evaluation, strategy_state, on_record, timeout=None):
        return {"kind": "final_summary", "rationale": f"Frozen replay ({self.mode}); no adaptive summary.",
                "online_execution_plan": current_plan, "next_plan": current_plan}

    def close(self):
        return None
