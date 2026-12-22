"""
Local Transformers Provider for PCA LLM Gateway.
Memory-guarded provider for running optional quantized models on local CPU/GPU.
Strictly safeguards against OOM on systems with constrained RAM (< 6.0 GB available).
"""

import asyncio
import json
import logging
import os
import time
from typing import Any, Dict, List, Optional

try:
    import psutil
except ImportError:
    psutil = None

from agent.llm_gateway.models import (
    LLMPlanOutput,
    LLMRequest,
    LLMResponse,
    LLMSubtaskSpec,
)
from agent.llm_gateway.providers.base import BaseLLMProvider

logger = logging.getLogger("PCA.LocalTransformersProvider")

MINIMUM_REQUIRED_RAM_BYTES = 6.0 * (1024**3)  # 6.0 GB minimum available RAM threshold


class LocalTransformersProvider(BaseLLMProvider):
    """
    Local model provider running HuggingFace transformers models locally.
    Enforces strict memory guarding to prevent system lockups on resource-constrained hosts.
    """

    def __init__(
        self,
        model_path: Optional[str] = None,
        min_ram_bytes: float = MINIMUM_REQUIRED_RAM_BYTES,
    ) -> None:
        self.model_path = model_path or os.environ.get("PCA_LLM_LOCAL_MODEL_PATH", "")
        self.min_ram_bytes = min_ram_bytes
        self.is_enabled = os.environ.get("PCA_LLM_LOCAL_ENABLED", "false").strip().lower() in (
            "true",
            "1",
            "yes",
        )
        self._model = None
        self._tokenizer = None
        self._loaded = False
        self.total_requests = 0
        self.successful_requests = 0
        self.last_latency_ms = 0.0

    @property
    def name(self) -> str:
        return "local_transformers"

    def check_memory_available(self) -> Dict[str, Any]:
        """
        Inspects host RAM using psutil to determine if loading a local model is safe.
        """
        if psutil is None:
            return {
                "safe": False,
                "reason": "psutil package is not installed",
                "available_gb": 0.0,
                "required_gb": self.min_ram_bytes / (1024**3),
            }

        mem = psutil.virtual_memory()
        available_bytes = mem.available
        available_gb = round(available_bytes / (1024**3), 2)
        required_gb = round(self.min_ram_bytes / (1024**3), 2)

        safe = available_bytes >= self.min_ram_bytes
        reason = (
            f"Available RAM ({available_gb} GB) satisfies required threshold ({required_gb} GB)"
            if safe
            else f"Available RAM ({available_gb} GB) is below safety threshold ({required_gb} GB)"
        )
        return {
            "safe": safe,
            "reason": reason,
            "available_gb": available_gb,
            "required_gb": required_gb,
            "total_gb": round(mem.total / (1024**3), 2),
        }

    def is_available(self) -> bool:
        """
        Returns True only if explicitly enabled, model path exists, and RAM is sufficient.
        """
        if not self.is_enabled:
            return False
        if not self.model_path or not os.path.exists(self.model_path):
            return False
        mem_check = self.check_memory_available()
        return bool(mem_check.get("safe", False))

    async def generate_plan(self, request: LLMRequest) -> LLMResponse:
        """
        Generates plan using local model, aborting safely if memory is insufficient.
        """
        start_time = time.perf_counter()
        self.total_requests += 1

        if not self.is_enabled:
            return LLMResponse(
                success=False,
                error="Local transformers provider is disabled (set PCA_LLM_LOCAL_ENABLED=true).",
                provider=self.name,
                latency_ms=0.0,
            )

        # Check memory guard
        mem_check = self.check_memory_available()
        if not mem_check.get("safe", False):
            logger.warning("Local LLM load aborted: %s", mem_check["reason"])
            return LLMResponse(
                success=False,
                error=f"LLM_LOCAL_UNAVAILABLE_MEMORY: {mem_check['reason']}",
                provider=self.name,
                latency_ms=0.0,
            )

        # Ensure model is loaded
        if not self._loaded:
            load_success, load_err = await asyncio.to_thread(self._load_model_safe)
            if not load_success:
                return LLMResponse(
                    success=False,
                    error=f"Local model loading failed: {load_err}",
                    provider=self.name,
                    latency_ms=0.0,
                )

        # Run inference in worker thread
        try:
            plan_output = await asyncio.to_thread(self._run_inference_sync, request)
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            self.last_latency_ms = elapsed_ms
            self.successful_requests += 1

            return LLMResponse(
                success=True,
                plan=plan_output,
                provider=self.name,
                latency_ms=elapsed_ms,
            )
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            logger.exception("Local model inference error: %s", exc)
            return LLMResponse(
                success=False,
                error=f"Local model inference error: {str(exc)}",
                provider=self.name,
                latency_ms=elapsed_ms,
            )

    def _load_model_safe(self) -> tuple[bool, Optional[str]]:
        """Synchronously loads tokenizer and model inside worker thread."""
        try:
            from transformers import AutoModelForCausalLM, AutoTokenizer
            import torch

            logger.info("Loading local model from %s...", self.model_path)
            self._tokenizer = AutoTokenizer.from_pretrained(self.model_path)
            self._model = AutoModelForCausalLM.from_pretrained(
                self.model_path,
                torch_dtype=torch.float32,
                device_map="cpu",
            )
            self._loaded = True
            logger.info("Local model successfully loaded on CPU.")
            return True, None
        except Exception as exc:
            logger.error("Failed to load local model: %s", exc)
            return False, str(exc)

    def _run_inference_sync(self, request: LLMRequest) -> LLMPlanOutput:
        """Runs synchronous model generation."""
        if self._model is None or self._tokenizer is None:
            raise RuntimeError("Model or tokenizer is not initialized.")

        prompt = (
            f"<|im_start|>system\nYou are PCA Task Planner. Output strict JSON with user_goal, "
            f"requested_actions, and subtasks.<|im_end|>\n"
            f"<|im_start|>user\n{request.user_prompt}<|im_end|>\n"
            f"<|im_start|>assistant\n"
        )
        inputs = self._tokenizer(prompt, return_tensors="pt")
        outputs = self._model.generate(
            **inputs,
            max_new_tokens=request.max_tokens,
            temperature=request.temperature,
            do_sample=False,
        )
        decoded = self._tokenizer.decode(
            outputs[0][inputs.input_ids.shape[1]:],
            skip_special_tokens=True,
        )

        try:
            data = json.loads(decoded)
        except json.JSONDecodeError:
            data = {"user_goal": request.user_prompt, "requested_actions": [], "subtasks": []}

        subtasks: List[LLMSubtaskSpec] = []
        for idx, item in enumerate(data.get("subtasks", []), start=1):
            if isinstance(item, dict):
                subtasks.append(
                    LLMSubtaskSpec(
                        id=int(item.get("id", idx)),
                        description=str(item.get("description", f"Step {idx}")),
                        capability=str(item.get("capability", "terminal")),
                        action=str(item.get("action", "execute_command")),
                        target=item.get("target"),
                        parameters=dict(item.get("parameters") or {}),
                        depends_on=list(item.get("depends_on") or []),
                    )
                )

        return LLMPlanOutput(
            user_goal=str(data.get("user_goal", request.user_prompt)),
            requested_actions=list(data.get("requested_actions", [])),
            subtasks=subtasks,
            raw_response=decoded,
        )

    def get_status(self) -> Dict[str, Any]:
        mem_check = self.check_memory_available()
        return {
            "name": self.name,
            "enabled": self.is_enabled,
            "loaded": self._loaded,
            "model_path": self.model_path if self.model_path else "NOT_CONFIGURED",
            "memory_guard": mem_check,
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "last_latency_ms": round(self.last_latency_ms, 2),
        }
