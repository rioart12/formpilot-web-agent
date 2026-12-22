"""
Fast-Path Language Routing Policy for Personal Cognitive Agent (PCA).

Determines whether a natural language utterance can be resolved deterministically
via the fast path (bypassing heavy LLM inference) or requires complex contextual /
semantic LLM interpretation.
"""

from enum import Enum
import re
from typing import NamedTuple, Optional, Tuple


class RoutingDecision(str, Enum):
    """Routing target for language understanding."""
    FAST_PATH_DETERMINISTIC = "fast_path_deterministic"
    HYBRID_LLM = "hybrid_llm"


class FastPathResult(NamedTuple):
    decision: RoutingDecision
    reason: str
    is_fast_path: bool


class FastPathRouter:
    """
    Evaluates natural language utterances against auditable, deterministic criteria
    to select between instant fast-path resolution and hybrid LLM interpretation.
    """

    # Markers indicating complex context, temporal references, or deictic ambiguity
    COMPLEX_CONTEXT_MARKERS = [
        r"\b(?:yang\s+tadi|yg\s+tadi|tadi|yang\s+ini|yg\s+ini|yang\s+itu|yg\s+itu)\b",
        r"\b(?:yang\s+satunya|yg\s+satunya|satunya)\b",
        r"\b(?:bukan\s+\w+[,\s]+maksud(?:nya)?)\b",
        r"\b(?:tempat\s+paper|folder\s+biasa|yang\s+biasa|yg\s+biasa)\b",
    ]

    # Markers indicating compound multi-step commands
    COMPOUND_MARKERS = [
        r"\b(?:terus|kemudian|lalu|setelah\s+itu|then|and\s+then|trs|lalu\s+simpan|terus\s+simpen)\b",
    ]

    # Markers indicating negation or cancellation
    NEGATION_MARKERS = [
        r"\b(?:jangan|nggak\s+usah|ga\s+usah|tidak\s+usah|jangan\s+jadi|don't|do\s+not)\b",
    ]

    # Pronouns that indicate under-specification
    AMBIGUOUS_PRONOUNS = {
        "itu", "ini", "yang itu", "yang ini", "yang tadi", "aplikasi", "app", "file", "folder",
    }

    # Direct, simple imperative patterns
    SIMPLE_PATTERNS = [
        # Buka / Open app
        (r"^(?:tolong\s+|please\s+|coba\s+|bang\s+)?(?:buka|open|launch|start)\s+([a-zA-Z0-9_\-\.\s]+)$", "simple_open_app"),
        # Buat folder / Create dir
        (r"^(?:tolong\s+|please\s+)?(?:buat\s+folder|mkdir|create\s+directory|create\s+folder)\s+([a-zA-Z0-9_\-\./\\]+)$", "simple_create_dir"),
        # Cari file / Search file
        (r"^(?:tolong\s+|please\s+)?(?:cari\s+file|find\s+file|search\s+file|temukan\s+file)\s+([a-zA-Z0-9_\-\.\*\?]+)$", "simple_search_file"),
        # Cek / Status
        (r"^(?:tolong\s+|please\s+)?(?:cek|check|status|version)\s+([a-zA-Z0-9_\-\.\s]+)$", "simple_check_status"),
        # Baca file / Read file
        (r"^(?:tolong\s+|please\s+)?(?:baca\s+file|read\s+file|cat|lihat\s+isi\s+file)\s+([a-zA-Z0-9_\-\./\\]+)$", "simple_read_file"),
    ]

    def evaluate(self, raw_text: str) -> FastPathResult:
        """
        Determines whether the given text should use fast-path deterministic execution.
        """
        text = raw_text.strip().lower()
        if not text:
            return FastPathResult(
                decision=RoutingDecision.FAST_PATH_DETERMINISTIC,
                reason="empty_input",
                is_fast_path=True,
            )

        # 1. Check for Complex Context / Deictic Anaphora
        for pattern in self.COMPLEX_CONTEXT_MARKERS:
            if re.search(pattern, text):
                return FastPathResult(
                    decision=RoutingDecision.HYBRID_LLM,
                    reason="contextual_reference_detected",
                    is_fast_path=False,
                )

        # 2. Check for Compound Multi-Clause Commands
        for pattern in self.COMPOUND_MARKERS:
            if re.search(pattern, text):
                return FastPathResult(
                    decision=RoutingDecision.HYBRID_LLM,
                    reason="compound_task_detected",
                    is_fast_path=False,
                )

        # 3. Check for Negation / Safety Constraints
        for pattern in self.NEGATION_MARKERS:
            if re.search(pattern, text):
                return FastPathResult(
                    decision=RoutingDecision.HYBRID_LLM,
                    reason="negation_constraint_detected",
                    is_fast_path=False,
                )

        # 4. Check for Simple Direct Imperative Patterns
        for regex_pattern, reason in self.SIMPLE_PATTERNS:
            match = re.match(regex_pattern, text)
            if match:
                target_phrase = match.group(1).strip()
                # Verify target is not an ambiguous generic pronoun
                if target_phrase in self.AMBIGUOUS_PRONOUNS:
                    return FastPathResult(
                        decision=RoutingDecision.HYBRID_LLM,
                        reason="ambiguous_pronoun_target",
                        is_fast_path=False,
                    )
                return FastPathResult(
                    decision=RoutingDecision.FAST_PATH_DETERMINISTIC,
                    reason=reason,
                    is_fast_path=True,
                )

        # Default fallback for arbitrary unclassified text: send through Hybrid LLM router
        return FastPathResult(
            decision=RoutingDecision.HYBRID_LLM,
            reason="general_natural_language",
            is_fast_path=False,
        )
