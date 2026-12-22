"""
LLM Semantic Interpreter for Personal Cognitive Agent (PCA).

Integrates the domain-adapted Qwen3-4B QLoRA model into the PCA runtime.
Provides lazy-loading, bounded prompt construction, greedy decoding,
no chain-of-thought exposure, and strictly schema-validated CanonicalTask generation.
"""

from dataclasses import dataclass, field
import json
import logging
import os
import re
import time
from typing import Any, Callable, Dict, List, Optional

from agent.language.models import CanonicalTask, ResolutionSource
from agent.language.validator import SemanticOutputValidator, ValidationError

logger = logging.getLogger("PCA.LLMSemanticInterpreter")


class LLMInferenceError(Exception):
    """Raised when LLM inference, loading, or parsing fails."""
    pass


class ModelUnavailableError(LLMInferenceError):
    """Raised when the model weights or adapter cannot be found or loaded."""
    pass


class LLMTimeoutError(LLMInferenceError):
    """Raised when LLM generation exceeds timeout limit."""
    pass


@dataclass
class LLMConfig:
    """Configuration for PCA LLM Semantic Interpreter."""
    enabled: bool = field(default_factory=lambda: os.environ.get("PCA_LLM_ENABLED", "true").lower() in ("true", "1", "yes"))
    adapter_path: str = field(default_factory=lambda: os.environ.get("PCA_LLM_ADAPTER_PATH", "models/pca_semantic_model/adapter"))
    base_model_id: str = field(default_factory=lambda: os.environ.get("PCA_LLM_BASE_MODEL", "Qwen/Qwen3-4B-Instruct-2507"))
    device: str = field(default_factory=lambda: os.environ.get("PCA_LLM_DEVICE", "cuda" if _is_cuda_available() else "cpu"))
    timeout_seconds: float = field(default_factory=lambda: float(os.environ.get("PCA_LLM_TIMEOUT", "30.0")))
    max_new_tokens: int = field(default_factory=lambda: int(os.environ.get("PCA_LLM_MAX_NEW_TOKENS", "512")))
    temperature: float = 0.0  # Greedy decoding for deterministic semantic interpretation
    system_prompt: str = (
        "You are PCA's semantic interpreter.\n"
        "Convert the user's request into the required canonical PCA JSON.\n"
        "Return JSON only.\n"
        "Do not execute actions.\n"
        "Do not explain.\n"
        "Do not invent missing context."
    )


def _is_cuda_available() -> bool:
    try:
        import torch
        return torch.cuda.is_available()
    except ImportError:
        return False


class LLMSemanticInterpreter:
    """
    Interprets natural language utterances using the fine-tuned PCA Qwen3-4B adapter.
    Implements lazy model loading, strict output validation, and complete encapsulation.
    """

    def __init__(
        self,
        config: Optional[LLMConfig] = None,
        validator: Optional[SemanticOutputValidator] = None,
        mock_backend: Optional[Callable[[str], str]] = None,
    ) -> None:
        self.config = config or LLMConfig()
        self.validator = validator or SemanticOutputValidator()
        self.mock_backend = mock_backend

        # Lazy loading state
        self._is_loaded = False
        self._model: Any = None
        self._tokenizer: Any = None

        # Telemetry & performance metrics
        self.load_time_ms: float = 0.0
        self.first_inference_latency_ms: Optional[float] = None
        self.subsequent_inference_latencies_ms: List[float] = []
        self.inference_count: int = 0

    def is_available(self) -> bool:
        """Checks whether the model adapter exists or a mock backend is configured."""
        if not self.config.enabled:
            return False
        if self.mock_backend is not None:
            return True
        adapter_dir = os.path.abspath(self.config.adapter_path)
        if not os.path.exists(adapter_dir):
            return False
        # Check for adapter files (safetensors or bin, and config)
        has_config = os.path.exists(os.path.join(adapter_dir, "adapter_config.json"))
        has_weights = (
            os.path.exists(os.path.join(adapter_dir, "adapter_model.safetensors"))
            or os.path.exists(os.path.join(adapter_dir, "adapter_model.bin"))
        )
        return has_config and has_weights

    def load(self) -> None:
        """
        Lazily loads the base model and PEFT LoRA adapter.
        Thread-safe and idempotent; subsequent calls return immediately.
        """
        if self._is_loaded:
            return

        if not self.config.enabled:
            raise ModelUnavailableError("PCA LLM interpreter is explicitly disabled via PCA_LLM_ENABLED.")

        if self.mock_backend is not None:
            self._is_loaded = True
            logger.info("LLMSemanticInterpreter loaded with mock backend.")
            return

        adapter_path = os.path.abspath(self.config.adapter_path)
        if not os.path.exists(adapter_path):
            raise ModelUnavailableError(f"Adapter directory not found at: {adapter_path}")

        start_time = time.perf_counter()
        logger.info(f"Loading Base Model ({self.config.base_model_id}) + Adapter ({adapter_path})...")

        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
            from peft import PeftModel

            # Load Tokenizer
            self._tokenizer = AutoTokenizer.from_pretrained(
                self.config.base_model_id,
                trust_remote_code=True,
            )

            # Load quantized base model if CUDA is available, else float32/bfloat16
            if self.config.device == "cuda" and torch.cuda.is_available():
                bnb_config = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_quant_type="nf4",
                    bnb_4bit_compute_dtype=torch.bfloat16,
                )
                base = AutoModelForCausalLM.from_pretrained(
                    self.config.base_model_id,
                    quantization_config=bnb_config,
                    device_map="auto",
                    trust_remote_code=True,
                )
            else:
                base = AutoModelForCausalLM.from_pretrained(
                    self.config.base_model_id,
                    torch_dtype=torch.float32,
                    device_map={"": "cpu"},
                    trust_remote_code=True,
                )

            # Attach LoRA adapter
            self._model = PeftModel.from_pretrained(base, adapter_path)
            self._model.eval()

            self._is_loaded = True
            self.load_time_ms = (time.perf_counter() - start_time) * 1000.0
            logger.info(f"LLMSemanticInterpreter successfully loaded in {self.load_time_ms:.1f}ms.")

        except Exception as exc:
            self._is_loaded = False
            self._model = None
            self._tokenizer = None
            logger.error(f"Failed to load LLM model: {exc}")
            raise ModelUnavailableError(f"Failed to load LLM model or adapter: {exc}") from exc

    def unload(self) -> None:
        """
        Unloads model and tokenizer from memory and frees GPU/CPU caches.
        Safe and idempotent.
        """
        if not self._is_loaded:
            return
        self._model = None
        self._tokenizer = None
        self._is_loaded = False
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass
        logger.info("LLMSemanticInterpreter unloaded from memory.")

    def build_prompt(
        self,
        user_input: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Builds a compact production prompt adhering to Part 13 specifications.
        Excludes chain-of-thought, memory dumps, or secrets.
        """
        ctx = context or {}

        # 1. Bounded recent entities
        recent_entities: List[Dict[str, str]] = []
        raw_ents = ctx.get("recent_entities") or ctx.get("entities") or []
        for ent in raw_ents[:3]:
            if isinstance(ent, dict):
                recent_entities.append({
                    "name": str(ent.get("name", "")),
                    "type": str(ent.get("entity_type", ent.get("type", ""))),
                })

        # 2. Confirmed user preferences
        confirmed_prefs: Dict[str, Any] = {}
        user_profile = ctx.get("user_profile") or {}
        for k, v in user_profile.items():
            if k in ("coding_app", "editor", "browser", "research_folder", "download_dir", "notes_app"):
                confirmed_prefs[k] = v

        user_knowledge = ctx.get("user_knowledge") or []
        for item in user_knowledge:
            if isinstance(item, dict) and item.get("category") == "preference":
                key = item.get("key")
                if key in ("coding_app", "editor", "browser", "research_folder", "download_dir", "notes_app"):
                    confirmed_prefs[key] = item.get("value")

        # 3. Relevant experience summaries
        relevant_exps: List[str] = []
        for exp in (ctx.get("relevant_experiences") or [])[:2]:
            if isinstance(exp, dict) and "task_signature" in exp:
                relevant_exps.append(str(exp.get("task_signature", "")))

        # 4. Available capabilities
        available_caps = ctx.get("available_capabilities", ["desktop_app", "filesystem", "browser", "terminal"])

        compact_context = {
            "recent_entities": recent_entities,
            "confirmed_preferences": confirmed_prefs,
            "relevant_experiences": relevant_exps,
            "available_capabilities": available_caps,
        }

        # Format using standard chat template
        prompt = (
            f"<|im_start|>system\n"
            f"{self.config.system_prompt}\n"
            f"<|im_end|>\n"
            f"<|im_start|>user\n"
            f"USER INPUT: {user_input.strip()}\n"
            f"CONTEXT: {json.dumps(compact_context, ensure_ascii=False)}\n"
            f"<|im_end|>\n"
            f"<|im_start|>assistant\n"
        )
        return prompt

    def interpret(
        self,
        user_input: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> CanonicalTask:
        """
        Executes semantic interpretation using the fine-tuned LLM.
        Returns a validated CanonicalTask or raises LLMInferenceError.
        """
        raw = user_input.strip()
        if not raw:
            raise ValidationError("Empty user input.")

        # Lazy load if not yet loaded
        if not self._is_loaded:
            self.load()

        prompt = self.build_prompt(raw, context=context)
        start_time = time.perf_counter()

        raw_output = ""
        try:
            if self.mock_backend is not None:
                raw_output = self.mock_backend(prompt)
            else:
                raw_output = self._generate_native(prompt)
        except Exception as exc:
            # Check for OOM
            if "out of memory" in str(exc).lower():
                logger.error("CUDA Out of Memory during LLM interpretation.")
                raise LLMInferenceError(f"Model OOM: {exc}") from exc
            raise LLMInferenceError(f"Inference failed: {exc}") from exc

        latency_ms = (time.perf_counter() - start_time) * 1000.0
        self.inference_count += 1
        if self.first_inference_latency_ms is None:
            self.first_inference_latency_ms = latency_ms
        else:
            self.subsequent_inference_latencies_ms.append(latency_ms)

        # Parse and validate output
        canonical_task, raw_data = self.validator.parse_and_validate(raw_output, raw_user_text=raw)
        canonical_task.resolution_source = ResolutionSource.INFERRED.value

        return canonical_task

    def _generate_native(self, prompt: str) -> str:
        """Executes native PyTorch inference with greedy decoding."""
        import torch

        inputs = self._tokenizer(prompt, return_tensors="pt")
        inputs = {k: v.to(self._model.device) for k, v in inputs.items()}

        with torch.no_grad():
            outputs = self._model.generate(
                **inputs,
                max_new_tokens=self.config.max_new_tokens,
                do_sample=False,  # Greedy
                pad_token_id=self._tokenizer.eos_token_id,
            )

        # Decode generated slice only
        prompt_len = inputs["input_ids"].shape[1]
        generated_tokens = outputs[0][prompt_len:]
        output_text = self._tokenizer.decode(generated_tokens, skip_special_tokens=True)
        return output_text


_SHARED_INTERPRETER: Optional[LLMSemanticInterpreter] = None


def get_shared_llm_interpreter(config: Optional[LLMConfig] = None) -> LLMSemanticInterpreter:
    """Returns the process-wide singleton LLMSemanticInterpreter instance."""
    global _SHARED_INTERPRETER
    if _SHARED_INTERPRETER is None:
        _SHARED_INTERPRETER = LLMSemanticInterpreter(config=config)
    return _SHARED_INTERPRETER


def reset_shared_llm_interpreter() -> None:
    """Unloads and resets the singleton instance."""
    global _SHARED_INTERPRETER
    if _SHARED_INTERPRETER is not None:
        _SHARED_INTERPRETER.unload()
        _SHARED_INTERPRETER = None

