"""
Telemetry and Structured Run Logger
Emits JSONL-compatible structured execution traces and experiment metadata.
Separately tracks execution, exploration, and restoration actions.
"""

import hashlib
import json
import time
from pathlib import Path
from typing import Dict, List, Any, Optional
from pydantic import BaseModel, Field

from asd_agent.state.models import Action, FormObservation


class ExperimentMetadata(BaseModel):
    """Metadata recorded at the start of every experimental trial."""
    model_config = {"protected_namespaces": ()}

    run_id: str
    agent_name: str
    form_id: str
    task_id: str
    random_seed: int = 42
    model_provider: str = "mock"
    model_name: str = "default"
    temperature: float = 0.0
    max_tokens: int = 1024
    max_steps: int = 40
    exploration_budget: int = 12
    browser_version: str = "Playwright/Chromium"
    benchmark_version: str = "1.0.0"


class RunLogger:
    """Records structured events in memory and appends to a JSONL log file."""

    def __init__(self, metadata: ExperimentMetadata, log_dir: Optional[Path] = None):
        self.metadata = metadata
        self.log_dir = log_dir
        self.events: List[Dict[str, Any]] = []
        self.counts: Dict[str, int] = {
            "execution_actions": 0,
            "exploration_actions": 0,
            "restoration_actions": 0,
            "invalid_actions": 0,
        }

        self.log_file = None
        if self.log_dir:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            self.log_file = self.log_dir / f"{self.metadata.run_id}.jsonl"
            # Write metadata header as first line
            self._append_line({"event_type": "METADATA", **self.metadata.model_dump()})

    def _append_line(self, data: Dict[str, Any]):
        self.events.append(data)
        if self.log_file:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(data) + "\n")

    @staticmethod
    def hash_observation(obs: FormObservation) -> str:
        """Computes a deterministic hash of the observable state for audit tracing."""
        canonical = {
            fid: {
                "visible": f.visible,
                "enabled": f.enabled,
                "required": f.required,
                "value": f.value,
                "options": f.options,
            }
            for fid, f in sorted(obs.fields.items())
        }
        raw_str = json.dumps(canonical, sort_keys=True)
        return hashlib.sha256(raw_str.encode("utf-8")).hexdigest()[:16]

    def log_step(
        self,
        step: int,
        obs: FormObservation,
        action: Action,
        state_changed: bool = False,
        extra_details: Optional[Dict[str, Any]] = None,
    ):
        """Records an action execution step."""
        act_type = action.action_type
        if act_type == "exploration":
            self.counts["exploration_actions"] += 1
        elif act_type == "restoration":
            self.counts["restoration_actions"] += 1
        else:
            self.counts["execution_actions"] += 1

        event = {
            "run_id": self.metadata.run_id,
            "agent": self.metadata.agent_name,
            "step": step,
            "observation_hash": self.hash_observation(obs),
            "action": {
                "op": action.op,
                "target": action.target,
                "value": action.value,
            },
            "action_type": action.action_type,
            "timestamp": time.time(),
            "state_changed": state_changed,
        }

        if action.rationale:
            event["rationale"] = action.rationale

        if extra_details:
            event.update(extra_details)

        self._append_line(event)

    def log_invalid_action(self, step: int, action: Action, reason: str):
        """Records an action rejected by the safety guard."""
        self.counts["invalid_actions"] += 1
        event = {
            "event_type": "INVALID_ACTION",
            "run_id": self.metadata.run_id,
            "agent": self.metadata.agent_name,
            "step": step,
            "action": {
                "op": action.op,
                "target": action.target,
                "value": action.value,
            },
            "reason": reason,
            "timestamp": time.time(),
        }
        self._append_line(event)
