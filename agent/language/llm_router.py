"""
Smart LLM Router for PCA.
Determines whether an instruction should be executed via FastPath,
Deterministic Planner, Remote/Local LLM, or User Clarification.
Auditable, deterministic, and latency-efficient.
"""

from dataclasses import dataclass, field
from enum import Enum
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("PCA.LLMRouter")


class RouteType(str, Enum):
    FASTPATH = "FASTPATH"
    DETERMINISTIC = "DETERMINISTIC"
    LLM = "LLM"
    CLARIFY = "CLARIFY"


@dataclass
class RoutingDecision:
    route: RouteType
    confidence: float
    reason: str
    normalized_input: str
    subtasks_estimate: int = 1
    llm_needed: bool = False
    telemetry: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "route": self.route.value,
            "confidence": self.confidence,
            "reason": self.reason,
            "normalized_input": self.normalized_input,
            "subtasks_estimate": self.subtasks_estimate,
            "llm_needed": self.llm_needed,
            "telemetry": self.telemetry,
        }


class SmartLLMRouter:
    """
    Classifies user natural language into the most efficient and accurate execution path.
    Prevents unnecessary LLM invocations on simple desktop actions.
    """

    # Bounded typo and casual slang mappings for Indonesian and English
    NORMALIZATION_RULES: List[Tuple[re.Pattern, str]] = [
        # Slang & typo verbs
        (re.compile(r"\b(bukak|bukain|buke|opn)\b", re.IGNORECASE), "buka"),
        (re.compile(r"\b(bkin|bikin|bikinin|bwat|creat)\b", re.IGNORECASE), "buat"),
        (re.compile(r"\b(cr|cariin|seacrh|serch)\b", re.IGNORECASE), "cari"),
        (re.compile(r"\b(hps|hapusin|dilit|delet)\b", re.IGNORECASE), "hapus"),
        (re.compile(r"\b(pindahin|pinda|geser)\b", re.IGNORECASE), "pindahkan"),
        (re.compile(r"\b(ganti\s+nama|ubahnama)\b", re.IGNORECASE), "rename"),
        (re.compile(r"\b(donlot|dwnload|dounload)\b", re.IGNORECASE), "download"),
        (re.compile(r"\b(jlnkan|jalanin|runing)\b", re.IGNORECASE), "jalankan"),
        # Conjunctions
        (re.compile(r"\b(trus|trs|abis\s+itu|abistu|lalu\s+kemudian)\b", re.IGNORECASE), "lalu"),
        (re.compile(r"\b(klo|kalo|jikalau)\b", re.IGNORECASE), "kalau"),
        # Pronouns & references
        (re.compile(r"\b(yg|yang)\s+tadi\b", re.IGNORECASE), "file tadi"),
        (re.compile(r"\b(filenya|file\s+ny)\b", re.IGNORECASE), "file-nya"),
        (re.compile(r"\b(pengaturan|seting|stelan)\b", re.IGNORECASE), "settings"),
    ]

    # FastPath direct application launchers
    FASTPATH_PATTERNS: List[re.Pattern] = [
        re.compile(r"^(?:buka|open|launch|start)\s+(?:aplikasi\s+)?(chrome|google\s+chrome|notepad|calculator|kalkulator|explorer|windows\s+explorer|terminal|cmd|powershell|settings|pengaturan)$", re.IGNORECASE),
        re.compile(r"^(?:chrome|notepad|calculator|kalkulator|explorer|cmd|powershell|settings)$", re.IGNORECASE),
    ]

    # Deterministic single and compound patterns
    DETERMINISTIC_PATTERNS: List[re.Pattern] = [
        re.compile(r"^(?:buat|create|mkdir)\s+(?:folder|direktori)\s+[a-zA-Z0-9_\-\.\/\\]+$", re.IGNORECASE),
        re.compile(r"^(?:cek|check|verifikasi)\s+(?:versi\s+)?(python|node|git|npm|pip|docker)$", re.IGNORECASE),
        re.compile(r"^(?:buka|open)\s+(?:file\s+|dokumen\s+)?[a-zA-Z0-9_\-\.\/\\]+\.(?:pdf|txt|docx|xlsx|csv|png|jpg|json|html|py)$", re.IGNORECASE),
        re.compile(r"^(?:buka|open)\s+(?:folder\s+)(?:downloads|desktop|documents|unduhan|dokumen)$", re.IGNORECASE),
        re.compile(r"^(?:cari|search|find)\s+(?:file\s+)?[a-zA-Z0-9_\-\.\*\?]+$", re.IGNORECASE),
        re.compile(r"^(?:baca|read|cat)\s+(?:isi\s+)?(?:file\s+)?[a-zA-Z0-9_\-\.\/\\]+$", re.IGNORECASE),
    ]

    # Sequence conjunction indicators for compound tasks
    CONJUNCTION_PATTERN = re.compile(
        r"(?:,\s*(?:lalu|terus|kemudian|setelah\s+itu|habis\s+itu|dan|trs|abis\s+itu)\s+)"
        r"|(?:\s+(?:lalu|terus|kemudian|setelah\s+itu|habis\s+itu|trs|abis\s+itu)\s+)"
        r"|(?:\s+then\s+|\s+and\s+then\s+|\s+after\s+that\s+)"
        r"|(?:\s+dan\s+(?=buka|cari|buat|download|simpan|pindahkan|rename|ganti|cek|jalankan|open|search|save|move|run|execute))"
        r"|(?:\s+and\s+(?=open|search|download|save|move|rename|create|check|run|execute))"
        r"|(?<=[a-zA-Z0-9_\-\.\'\"]),\s+(?=(?:buka|cari|buat|download|simpan|pindahkan|rename|ganti|cek|jalankan|open|search|save|move|create|check|run|execute)\b)"
        r"|\b(?:lalu|terus|kemudian|setelah\s+itu|habis\s+itu|then|and\s+then|after\s+that)\b",
        re.IGNORECASE,
    )

    def __init__(self) -> None:
        pass

    def normalize(self, text: str) -> str:
        """Applies bounded typo and casual slang normalization without changing meaning."""
        s = text.strip()
        for pattern, replacement in self.NORMALIZATION_RULES:
            s = pattern.sub(replacement, s)
        s = re.sub(r"\s+", " ", s).strip()
        return s

    def route(self, user_input: str, context: Optional[Dict[str, Any]] = None) -> RoutingDecision:
        """
        Determines the optimal execution route for a given user input.
        Returns RoutingDecision with audit reason and telemetry.
        """
        start_time = time.perf_counter()
        normalized = self.normalize(user_input)

        if not normalized:
            decision = RoutingDecision(
                route=RouteType.CLARIFY,
                confidence=1.0,
                reason="Input text is empty.",
                normalized_input="",
                subtasks_estimate=0,
                llm_needed=False,
            )
            self._attach_telemetry(decision, start_time)
            return decision

        # 1. Check for FastPath (Simple exact matches)
        for fp in self.FASTPATH_PATTERNS:
            if fp.match(normalized):
                decision = RoutingDecision(
                    route=RouteType.FASTPATH,
                    confidence=0.99,
                    reason="Exact simple application launch mapped to FastPath.",
                    normalized_input=normalized,
                    subtasks_estimate=1,
                    llm_needed=False,
                )
                self._attach_telemetry(decision, start_time)
                return decision

        # 2. Check for Ambiguity requiring user clarification
        vague_patterns = [
            re.compile(r"^(?:tolong\s+)?(?:buka|open|lihat|baca)?\s*(?:file\s+|dokumen\s+)?(?:yang\s+)?(?:itu|tadi|ini|barusan)(?:\s+aja)?$", re.IGNORECASE),
            re.compile(r"^(?:itu|yang\s+itu|yang\s+tadi|itu\s+aja|file\s+tadi|dokumen\s+tadi|file-nya)$", re.IGNORECASE),
            re.compile(r"^(?:buka|open|baca)\s+(?:file\s+tadi|dokumen\s+tadi|file-nya)$", re.IGNORECASE),
        ]
        if (
            normalized.lower() in ("buka", "open", "buat", "create", "cari", "search", "hapus", "delete", "pindahkan", "move")
            or any(vp.match(normalized.lower()) for vp in vague_patterns)
        ):
            decision = RoutingDecision(
                route=RouteType.CLARIFY,
                confidence=0.60,
                reason=f"Ambiguous or underspecified pronoun/reference in input: '{normalized}'",
                normalized_input=normalized,
                subtasks_estimate=1,
                llm_needed=False,
            )
            self._attach_telemetry(decision, start_time)
            return decision

        # 3. Check for Deterministic single patterns
        for dp in self.DETERMINISTIC_PATTERNS:
            if dp.match(normalized):
                decision = RoutingDecision(
                    route=RouteType.DETERMINISTIC,
                    confidence=0.95,
                    reason="Single-action deterministic capability pattern matched.",
                    normalized_input=normalized,
                    subtasks_estimate=1,
                    llm_needed=False,
                )
                self._attach_telemetry(decision, start_time)
                return decision

        # 4. Check for Compound sequence clauses
        conjunctions = self.CONJUNCTION_PATTERN.findall(normalized)
        clause_count = len(conjunctions) + 1
        if clause_count == 1 and "," in normalized:
            parts = [p.strip() for p in normalized.split(",") if p.strip()]
            if len(parts) > 1:
                clause_count = len(parts)

        if clause_count > 1:
            has_advanced_keywords = any(kw in normalized.lower() for kw in [
                "profile", "profil", "paper", "summarize", "rangkum",
                "analisis", "ekstrak", "bandingkan", "sesuai", "kalau cocok",
                "klasifikasikan", "tergantung", "opsional", "grafik", "kuartal",
                "jelaskan", "rekomendasikan", "tutorial", "langkah", "panduan",
            ])

            if has_advanced_keywords or clause_count >= 5:
                # Highly complex or multi-parameter semantic task -> LLM + Planner
                decision = RoutingDecision(
                    route=RouteType.LLM,
                    confidence=0.90,
                    reason=f"Multi-step compound task ({clause_count} clauses) with high semantic complexity requires LLM decomposition.",
                    normalized_input=normalized,
                    subtasks_estimate=clause_count,
                    llm_needed=True,
                )
                self._attach_telemetry(decision, start_time)
                return decision
            else:
                # Standard sequential compound task -> Deterministic Long-Horizon Planner
                decision = RoutingDecision(
                    route=RouteType.DETERMINISTIC,
                    confidence=0.92,
                    reason=f"Standard sequential multi-action command ({clause_count} clauses) handled by Long-Horizon Planner.",
                    normalized_input=normalized,
                    subtasks_estimate=clause_count,
                    llm_needed=False,
                )
                self._attach_telemetry(decision, start_time)
                return decision

        # 5. Open-ended or complex single action -> LLM
        is_freeform = len(normalized.split()) > 7 or any(kw in normalized.lower() for kw in [
            "tolong", "bisa bantu", "carikan", "bagaimana", "rekomendasikan", "jelaskan", "buatkan"
        ])

        if is_freeform:
            decision = RoutingDecision(
                route=RouteType.LLM,
                confidence=0.85,
                reason="Natural language phrasing requires semantic interpretation via LLM.",
                normalized_input=normalized,
                subtasks_estimate=max(clause_count, 1),
                llm_needed=True,
            )
        else:
            decision = RoutingDecision(
                route=RouteType.DETERMINISTIC,
                confidence=0.80,
                reason="Default deterministic fallback for standard command structure.",
                normalized_input=normalized,
                subtasks_estimate=1,
                llm_needed=False,
            )

        self._attach_telemetry(decision, start_time)
        return decision

    def _attach_telemetry(self, decision: RoutingDecision, start_time: float) -> None:
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        decision.telemetry = {
            "routing_decision": decision.route.value,
            "llm_used": decision.llm_needed,
            "llm_provider": None,
            "llm_latency_ms": 0.0,
            "routing_latency_ms": round(elapsed_ms, 3),
            "latency_us": max(1.0, round(elapsed_ms * 1000.0, 1)),
        }
