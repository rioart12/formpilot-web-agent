"""
Structured Output Validator for LLM Semantic Interpretation in PCA.

Validates that raw outputs from the LLM conform strictly to the CanonicalTask schema,
rejecting free-form prose, arbitrary execution fields, tool directives, and malformed JSON.
"""

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from agent.language.models import (
    CanonicalEntity,
    CanonicalIntent,
    CanonicalTask,
    LanguageStyle,
    ResolutionSource,
)


class ValidationError(Exception):
    """Raised when LLM output violates schema or safety boundaries."""
    pass


class SemanticOutputValidator:
    """
    Validates and parses raw LLM output into a CanonicalTask.
    Ensures that LLM output is purely semantic and contains no executable tool directives.
    """

    # Prohibited top-level or nested keys that suggest tool invocation or command execution
    DISALLOWED_EXECUTION_KEYS = {
        "tool", "tool_call", "tool_calls", "function", "function_call",
        "command", "shell_command", "bash", "powershell", "cmd", "exec", "eval",
        "action_execution", "system_prompt", "execute", "run_command", "run_script",
    }

    VALID_INTENTS = {intent.value for intent in CanonicalIntent}
    VALID_CAPABILITY_HINTS = {
        "browser", "filesystem", "terminal", "desktop_app",
        "browser_download", "general", "none", "",
    }

    def clean_json_text(self, raw_output: str) -> str:
        """
        Cleans minor Markdown code fences and whitespace from raw LLM output.
        Rejects free-form prose, conversational preambles, or multi-block outputs.
        """
        text = raw_output.strip()

        # Remove chain-of-thought blocks if present (<think>...</think>)
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()

        # Check for markdown code fences
        if "```" in text:
            # Match standard ```json ... ``` or ``` ... ```
            fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
            if fence_match:
                extracted = fence_match.group(1).strip()
                # Verify there is no substantial conversational prose outside the fence
                preamble = text[:fence_match.start()].strip()
                postamble = text[fence_match.end():].strip()
                if len(preamble.split()) > 5 or len(postamble.split()) > 5:
                    raise ValidationError("Output contains conversational prose outside JSON code block.")
                text = extracted

        # Must start with { and end with }
        if not (text.startswith("{") and text.endswith("}")):
            raise ValidationError("Output is not a valid JSON object structure.")

        return text

    def parse_and_validate(self, raw_output: str, raw_user_text: str = "") -> Tuple[CanonicalTask, Dict[str, Any]]:
        """
        Parses raw text into JSON, validates all fields against PCA canonical schema,
        and constructs a validated CanonicalTask.
        """
        cleaned_text = self.clean_json_text(raw_output)

        try:
            data = json.loads(cleaned_text)
        except json.JSONDecodeError as exc:
            raise ValidationError(f"Invalid JSON syntax: {exc}") from exc

        if not isinstance(data, dict):
            raise ValidationError("JSON root must be an object (dictionary).")

        # 1. Prohibit tool-call and arbitrary execution directives
        self._check_for_execution_injection(data)

        # 2. Validate Intent
        raw_intent = data.get("intent")
        if not raw_intent or not isinstance(raw_intent, str):
            raise ValidationError("Missing or non-string 'intent' field.")

        intent_upper = raw_intent.strip().upper()
        if intent_upper not in self.VALID_INTENTS:
            raise ValidationError(f"Invalid or unsupported intent '{raw_intent}'. Must be one of {sorted(self.VALID_INTENTS)}.")
        intent = CanonicalIntent(intent_upper)

        # 3. Validate Target
        target = data.get("target")
        if target is not None and not isinstance(target, str):
            raise ValidationError("Field 'target' must be a string or null.")
        if isinstance(target, str):
            target = target.strip() or None

        # 4. Validate Entities
        raw_entities = data.get("entities", [])
        if not isinstance(raw_entities, list):
            raise ValidationError("Field 'entities' must be a list.")
        
        entities: List[CanonicalEntity] = []
        for idx, ent in enumerate(raw_entities):
            if not isinstance(ent, dict):
                raise ValidationError(f"Entity at index {idx} must be an object.")
            name = ent.get("name")
            entity_type = ent.get("entity_type")
            if not name or not isinstance(name, str):
                raise ValidationError(f"Entity at index {idx} missing valid 'name' string.")
            if not entity_type or not isinstance(entity_type, str):
                raise ValidationError(f"Entity at index {idx} missing valid 'entity_type' string.")
            
            entities.append(CanonicalEntity(
                name=name.strip(),
                entity_type=entity_type.strip(),
                resolved_value=ent.get("resolved_value"),
                confidence=float(ent.get("confidence", 1.0)),
                metadata=ent.get("metadata", {}) if isinstance(ent.get("metadata"), dict) else {},
            ))

        # 5. Validate Constraints & References
        constraints = data.get("constraints", [])
        if not isinstance(constraints, list) or not all(isinstance(c, str) for c in constraints):
            raise ValidationError("Field 'constraints' must be a list of strings.")

        references = data.get("references", {})
        if isinstance(references, list):
            # Normalize list of references to dictionary
            references = {f"ref_{i}": ref for i, ref in enumerate(references)}
        elif not isinstance(references, dict):
            raise ValidationError("Field 'references' must be a dict or list.")

        # 6. Validate Subtasks
        raw_subtasks = data.get("subtasks", data.get("sub_tasks", []))
        if not isinstance(raw_subtasks, list):
            raise ValidationError("Field 'subtasks' must be a list.")
        subtasks: List[Dict[str, Any]] = []
        for idx, st in enumerate(raw_subtasks):
            if not isinstance(st, dict):
                raise ValidationError(f"Subtask at index {idx} must be an object.")
            sub_intent = st.get("intent", "").upper()
            if sub_intent and sub_intent not in self.VALID_INTENTS:
                raise ValidationError(f"Subtask at index {idx} has invalid intent '{sub_intent}'.")
            subtasks.append({
                "clause": st.get("clause", ""),
                "intent": sub_intent or intent.value,
                "target": st.get("target"),
            })

        # 7. Validate Capability Hint
        cap_hint = data.get("capability_hint")
        if cap_hint is not None:
            if not isinstance(cap_hint, str):
                raise ValidationError("Field 'capability_hint' must be a string or null.")
            cap_hint = cap_hint.strip().lower()
            if cap_hint and cap_hint not in self.VALID_CAPABILITY_HINTS:
                raise ValidationError(f"Invalid capability_hint '{cap_hint}'.")

        # 8. Validate Ambiguity / Requires Clarification
        requires_clarification = data.get("requires_clarification", False)
        ambiguity = data.get("ambiguity", requires_clarification)
        if not isinstance(ambiguity, bool):
            raise ValidationError("Field 'ambiguity' or 'requires_clarification' must be boolean.")

        ambiguity_candidates = data.get("ambiguity_candidates", [])
        if not isinstance(ambiguity_candidates, list):
            ambiguity_candidates = []

        # 9. Language & Style
        language = str(data.get("language", "en")).strip() or "en"
        style = str(data.get("style", "formal")).strip() or "formal"
        confidence = float(data.get("confidence", 0.95))

        # Resolution source
        res_source = data.get("resolution_source", ResolutionSource.INFERRED.value)

        canonical_task = CanonicalTask(
            intent=intent,
            target=target,
            raw_text=raw_user_text or data.get("raw_text", ""),
            normalized_text=data.get("normalized_text", raw_user_text or ""),
            entities=entities,
            constraints=constraints,
            references=references,
            language=language,
            style=style,
            confidence=confidence,
            ambiguity=ambiguity,
            ambiguity_candidates=ambiguity_candidates,
            resolution_source=res_source,
            sub_tasks=subtasks,
        )

        return canonical_task, data

    def _check_for_execution_injection(self, data: Dict[str, Any]) -> None:
        """Recursively checks for forbidden execution keys."""
        for key, value in data.items():
            if key.lower() in self.DISALLOWED_EXECUTION_KEYS:
                raise ValidationError(f"Forbidden execution directive key '{key}' found in LLM output.")
            if isinstance(value, dict):
                self._check_for_execution_injection(value)
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, dict):
                        self._check_for_execution_injection(item)
