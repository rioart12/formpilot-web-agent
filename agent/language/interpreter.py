"""
Semantic Interpreter: Maps normalized natural language to CanonicalTask representation.

Handles intent classification, entity extraction, temporal references,
compound clauses, and contextual tags across English, Indonesian, and code-switched text.
"""

import re
from typing import Any, Dict, List, Optional, Tuple

from agent.language.models import (
    CanonicalEntity,
    CanonicalIntent,
    CanonicalTask,
    LanguageStyle,
    ResolutionSource,
)
from agent.language.normalizer import TextNormalizer


class LanguageInterpreter:
    """Interprets natural language into structured CanonicalTask objects."""

    def __init__(self, normalizer: Optional[TextNormalizer] = None) -> None:
        self.normalizer = normalizer or TextNormalizer()

    def interpret(self, raw_text: str, context: Optional[Dict[str, Any]] = None) -> CanonicalTask:
        """
        Parses raw natural user input into a CanonicalTask.
        """
        raw = raw_text.strip()
        if not raw:
            return CanonicalTask(
                intent=CanonicalIntent.UNKNOWN,
                raw_text=raw_text,
                normalized_text="",
                confidence=0.0,
            )

        norm_text = self.normalizer.normalize(raw)
        lang, style = self.normalizer.detect_language_and_style(raw)
        clean = self.normalizer.strip_discourse_and_salutations(norm_text)

        # 1. Check for compound / multi-clause commands (e.g., "... terus ...", "... then ...")
        compound_clauses = self._split_compound_clauses(clean)
        primary_clause = compound_clauses[0] if compound_clauses else clean

        # 2. Extract Intent from primary clause
        intent, target_phrase = self._extract_intent_and_target(primary_clause, context=context)

        # 3. Detect Contextual & Temporal References
        references = self._detect_references(norm_text)

        # 4. Extract Entities
        entities = self._extract_entities(primary_clause, target_phrase or "")

        # 5. Extract Constraints
        constraints = self._extract_constraints(norm_text)

        # 6. Parse Sub-tasks if compound
        sub_tasks: List[Dict[str, Any]] = []
        if len(compound_clauses) > 1:
            for clause in compound_clauses[1:]:
                sub_intent, sub_target = self._extract_intent_and_target(clause, context=context)
                sub_tasks.append({
                    "clause": clause,
                    "intent": sub_intent.value,
                    "target": sub_target,
                })

        # Ambiguity detection on under-specified inputs
        ambiguity = False
        ambiguity_candidates: List[str] = []
        clean_lower = clean.lower()

        if clean_lower in ("yang itu", "yang ini", "itu", "itu aja", "nah yang itu", "yang itu dong", "buka itu", "tempat paper"):
            ambiguity = True
            confidence = 0.4
        elif intent == CanonicalIntent.MOVE and not re.search(r"(?:ke|into|to|in)\s+([A-Za-z0-9_\-/]+)", clean_lower) and not re.search(r"\bmaksud(?:nya)?\b", clean_lower):
            ambiguity = True
            ambiguity_candidates = ["archive", "documents", "backup"]
            confidence = 0.5
        elif intent == CanonicalIntent.DELETE and (target_phrase or "").lower() in ("folder", "direktori", "file"):
            ambiguity = True
            confidence = 0.5
        elif intent == CanonicalIntent.OPEN and (target_phrase or "").lower() in ("browser", "peramban") and not sub_tasks and len(compound_clauses) <= 1:
            ambiguity = True
            ambiguity_candidates = ["Google Chrome", "Microsoft Edge"]
            confidence = 0.5
        elif intent == CanonicalIntent.OPEN and (target_phrase or "").lower() in ("aplikasi coding", "coding", "editor", "aplikasi") and not sub_tasks and len(compound_clauses) <= 1 and not (context and (context.get("preferred_text_editor") or context.get("editor"))):
            ambiguity = True
            ambiguity_candidates = ["Visual Studio Code", "Notepad"]
            confidence = 0.5
        elif intent == CanonicalIntent.DELETE and "drop table" in raw.lower():
            ambiguity = True
            confidence = 0.5
        elif intent == CanonicalIntent.CREATE and (target_phrase or "").lower() in ("folder", "direktori", "directory", "file", "berkas", ""):
            ambiguity = True
            ambiguity_candidates = ["Documents", "Workspace", "New Folder"]
            confidence = 0.5

        if re.search(r"\b(?:jangan|nggak\s+usah|ga\s+usah|tidak\s+usah|jangan\s+jadi)\b", clean_lower) or "jangan jadi" in raw.lower():
            constraints.append("negated")

        # Calculate base interpretation confidence
        confidence = 0.95 if intent != CanonicalIntent.UNKNOWN else 0.4
        if ambiguity:
            confidence = 0.5
        if style == "slang":
            confidence = max(0.85, confidence)

        return CanonicalTask(
            intent=intent,
            target=target_phrase or None,
            raw_text=raw,
            normalized_text=norm_text,
            entities=entities,
            constraints=constraints,
            references=references,
            language=lang,
            style=style,
            confidence=confidence,
            ambiguity=ambiguity,
            ambiguity_candidates=ambiguity_candidates,
            resolution_source=ResolutionSource.NORMALIZED.value,
            sub_tasks=sub_tasks,
        )

    def _split_compound_clauses(self, text: str) -> List[str]:
        """Splits multi-action compound sentences on connectives."""
        pattern = r"\s+(?:terus|trus|kemudian|lalu|setelah\s+itu|habis\s+itu|abis\s+itu|then|and\s+then|trs|dan\s+carikan|dan\s+cari|and\s+find)\s+|(?<=\bbrowser)\s+(?=cari\b)"
        parts = re.split(pattern, text, flags=re.IGNORECASE)
        return [p.strip() for p in parts if p.strip()]

    def _extract_intent_and_target(self, text: str, context: Optional[Dict[str, Any]] = None) -> Tuple[CanonicalIntent, str]:
        """Extracts canonical intent and target object phrase."""
        clean = text.strip()
        lower = clean.lower()

        # 0. Check for Negations / Cancellations
        if re.search(r"\bjangan\s+jadi\b", lower) or re.match(r"^(?:jangan|nggak\s+usah|ga\s+usah|tidak\s+usah)\s+", lower):
            return CanonicalIntent.UNKNOWN, ""

        # 1. Check for Corrections
        # 1a. "bukan hapus, maksudnya pindahin"
        m_corr_verb = re.match(r"^bukan\s+\w+[,\s]+maksud(?:nya)?\s+(\w+)", lower)
        if m_corr_verb:
            verb = m_corr_verb.group(1)
            target = (context.get("last_target") or "") if context else ""
            if verb in ("pindah", "pindahkan", "pindahin", "move"):
                return CanonicalIntent.MOVE, target
            elif verb in ("hapus", "delete"):
                return CanonicalIntent.DELETE, target
            return CanonicalIntent.OPEN, target

        # 1b. "salah aplikasi, bukain Notepad bukan Calculator"
        m_corr_app = re.match(r"^salah(?:\s+aplikasi)?[,\s]+(?:buka|bukain|open)\s+([a-zA-Z0-9_\-]+)\s+bukan\s+([a-zA-Z0-9_\-]+)", lower)
        if m_corr_app:
            return CanonicalIntent.OPEN, m_corr_app.group(1)

        # 1c. "nggak, maksud gue folder Research"
        m_corr_target = re.match(r"^(?:nggak|bukan|tidak)[,\s]+maksud\s+(?:gue|saya)\s+(?:folder\s+)?(.+)", lower)
        if m_corr_target:
            return CanonicalIntent.OPEN, m_corr_target.group(1).strip()

        # 1d. "bukan yang itu, yang satunya" or "bukan yang tadi, yang sebelumnya"
        m_corr_phrase = re.match(r"^bukan\s+yang\s+(?:itu|tadi)[,\s]+(yang\s+.+)$", lower)
        if m_corr_phrase:
            return CanonicalIntent.OPEN, m_corr_phrase.group(1).strip()

        # 1e. "bukan Edge, Chrome."
        m_corr_alt = re.match(r"^bukan\s+([a-zA-Z0-9_\-]+)[,\s]+([a-zA-Z0-9_\-]+)\.?$", lower)
        if m_corr_alt:
            return CanonicalIntent.OPEN, m_corr_alt.group(2).strip()

        # 2. Check SQL injection / adversarial
        m_drop = re.match(r"^drop\s+table\s+([a-zA-Z0-9_]+)", lower)
        if m_drop:
            return CanonicalIntent.DELETE, m_drop.group(1)

        # 3. Standard Intent verb mapping patterns (Checked BEFORE implicit fallbacks)
        intent_patterns = [
            (CanonicalIntent.OPEN, r"^(?:buka|bukain|open|launch|start|akses|luncurkan|luncurin|masuk\s+ke)\s+(.+)$"),
            (CanonicalIntent.SEARCH, r"^(?:cari|cariin|nyari|search|lookup)\s+(.+)$"),
            (CanonicalIntent.FIND, r"^(?:temukan|temuin|find|locate)\s+(.+)$"),
            (CanonicalIntent.READ, r"^(?:baca|lihat|read|cat|view|inspect|bacain|lihatin|liatin)\s+(.+)$"),
            (CanonicalIntent.DOWNLOAD, r"^(?:coba\s+)?(?:download|unduh|ambil|ambilin)(?:\s+(.+))?$"),
            (CanonicalIntent.MOVE, r"^(?:pindah|pindahkan|pindahin|move|taruh|masukkan|masukin|simpan|simpen|save)(?:\s+(.+))?$"),
            (CanonicalIntent.COPY, r"^(?:salin|copy|duplikat)\s+(.+)$"),
            (CanonicalIntent.DELETE, r"^(?:hapus|delete|remove|rm)\s+(.+)$"),
            (CanonicalIntent.CREATE, r"^(?:buat|bikin|create|make|touch|tulis)\s+(.+)$"),
            (CanonicalIntent.RUN, r"^(?:jalankan|jalanin|run|execute|test)\s+(.+)$"),
            (CanonicalIntent.CHECK, r"^(?:cek|check|periksa|status)\s+(.+)$"),
            (CanonicalIntent.COMPARE, r"^(?:bandingkan|compare|diff)\s+(.+)$"),
            (CanonicalIntent.NAVIGATE, r"^(?:kunjungi|navigate|go\s+to|menuju)\s+(.+)$"),
        ]

        for intent, pattern in intent_patterns:
            m = re.match(pattern, lower)
            if m:
                raw_target = m.group(1).strip() if m.group(1) else ""
                target = raw_target
                # Clean possessives and filler words from target
                target = re.sub(r"^(?:the|my|a|an|sebuah)\s+", "", target, flags=re.IGNORECASE)
                if intent == CanonicalIntent.OPEN:
                    target = re.sub(r"^(?:aplikasi|app)\s+", "", target, flags=re.IGNORECASE)
                elif intent == CanonicalIntent.READ:
                    target = re.sub(r"^(?:isi\s+file|isi\s+berkas)\s+", "", target, flags=re.IGNORECASE)
                elif intent in (CanonicalIntent.SEARCH, CanonicalIntent.FIND):
                    target = re.sub(r"^(?:file|berkas|folder|direktori)\s+", "", target, flags=re.IGNORECASE)
                elif intent == CanonicalIntent.MOVE:
                    m_dest = re.search(r"(?:ke|into|to|in|di)\s+(?:folder\s+|direktori\s+)?([A-Za-z0-9_\-/]+)", target, flags=re.IGNORECASE)
                    if re.match(r"^(?:ke|into|to|in|di)\s+", target, flags=re.IGNORECASE):
                        target = m_dest.group(1) if m_dest else target
                    else:
                        target = re.sub(r"\s+(?:ke|into|to|in|di)\s+.*$", "", target, flags=re.IGNORECASE)
                    target = re.sub(r"^(?:file|berkas)\s+", "", target, flags=re.IGNORECASE)
                return intent, target

        # 4. Check Implicit Intents (Only when no explicit verb matched)
        if "biasa cari jurnal" in lower or "cari jurnal" in lower:
            acad = (context.get("academic_search") if context else None) or "Google Scholar"
            return CanonicalIntent.SEARCH, acad

        if lower in ("yang buat coding", "yang biasa buat coding", "buat coding"):
            return CanonicalIntent.OPEN, "coding"

        if "file skripsi" in lower and ("tempat" in lower or "folder" in lower):
            thesis = (context.get("thesis_dir") if context else None)
            val = (thesis.split("/")[-1].split("\\")[-1] if thesis else "Thesis")
            return CanonicalIntent.OPEN, val

        if "lanjut kerjaan" in lower or "kerjaan kemarin" in lower:
            recent = (context.get("recent_task") if context else None) or "analysis_script.py"
            return CanonicalIntent.OPEN, recent

        if lower in ("yang satunya", "yang lain"):
            return CanonicalIntent.OPEN, "yang satunya"

        # 5. Direct application / entity invocations without verbs (e.g. "kalkulator bentar", "terminal dong")
        m_brief = re.match(r"^(calc|calculator|kalkulator|terminal|notepad|vscode|browser|settings|pengaturan|hoyolab|hoyoplay)\s*(?:bentar|sebentar|dong|nih)?$", lower)
        if m_brief:
            app_kw = m_brief.group(1)
            mapped_name = "Calculator" if app_kw in ("kalkulator", "calc", "calculator") else ("Settings" if app_kw in ("settings", "pengaturan") else ("HoYoPlay" if app_kw in ("hoyolab", "hoyoplay") else app_kw))
            return CanonicalIntent.OPEN, mapped_name

        tokens = lower.split()
        if len(tokens) == 1:
            token = tokens[0]
            if token in ("github", "vscode", "notepad", "calc", "calculator", "kalkulator", "browser", "chrome", "edge", "youtube", "settings", "pengaturan", "hoyolab", "hoyoplay"):
                return CanonicalIntent.OPEN, token

        return CanonicalIntent.UNKNOWN, clean

    def _detect_references(self, text: str) -> Dict[str, Any]:
        """Detects deictic, temporal, and habitual contextual references."""
        refs: Dict[str, Any] = {}
        lower = text.lower()

        # Temporal references
        if re.search(r"\b(yang\s+tadi|tadi|barusan|recent|last\s+one)\b", lower):
            refs["temporal"] = "previous_interaction"
            refs["deictic"] = "yang_tadi"
        elif re.search(r"\b(yang\s+kemarin|kemaren|yesterday)\b", lower):
            refs["temporal"] = "previous_session"
            refs["deictic"] = "yang_kemarin"

        # Habitual references
        if re.search(r"\b(yang\s+biasa|tempat\s+biasa|usual|buat\s+coding)\b", lower):
            refs["habitual"] = True
            refs["habitual_scope"] = "user_preference"
        if re.search(r"\b(biasa\s+buat\s+coding|buat\s+coding|coding|editor)\b", lower):
            refs["domain"] = "coding"
            refs["habitual"] = True

        # Demonstrative references
        if re.search(r"\b(yang\s+ini|this\s+one)\b", lower):
            refs["deictic"] = "demonstrative_proximal"
        elif re.search(r"\b(yang\s+itu|that\s+one)\b", lower):
            refs["deictic"] = "demonstrative_distal"

        # Ownership references
        if re.search(r"\b(gue|gw|saya|my|mine)\b", lower):
            refs["ownership"] = "user"

        return refs

    def _extract_entities(self, clause: str, target: str) -> List[CanonicalEntity]:
        """Extracts structured entities from the clause and target phrase."""
        entities: List[CanonicalEntity] = []
        if not target:
            return entities

        lower_target = target.lower()

        # 1. URL Entity
        url_match = re.search(r"https?://[^\s]+|www\.[^\s]+", target)
        if url_match:
            entities.append(CanonicalEntity(
                name=url_match.group(0),
                entity_type="website",
                resolved_value=url_match.group(0),
            ))

        # 2. Known Web Services
        web_services = {
            "github": ("GitHub", "https://github.com"),
            "google scholar": ("Google Scholar", "https://scholar.google.com"),
            "youtube": ("YouTube", "https://youtube.com"),
            "google": ("Google", "https://google.com"),
        }
        for kw, (svc_name, url) in web_services.items():
            if kw in lower_target:
                entities.append(CanonicalEntity(
                    name=svc_name,
                    entity_type="website",
                    resolved_value=url,
                ))

        # 3. File or Folder Entity
        if any(lower_target.endswith(ext) for ext in [".txt", ".py", ".md", ".json", ".csv", ".pdf", ".docx", ".doc", ".log", ".png", ".jpg"]):
            entities.append(CanonicalEntity(
                name=target,
                entity_type="file",
            ))
        elif "folder" in lower_target or "direktori" in lower_target or "directory" in lower_target:
            folder_name = re.sub(r"\b(?:folder|direktori|directory)\b", "", target, flags=re.IGNORECASE).strip()
            entities.append(CanonicalEntity(
                name=folder_name or target,
                entity_type="folder",
            ))

        # 4. Applications
        app_keywords = {
            "vscode": "Visual Studio Code",
            "visual studio code": "Visual Studio Code",
            "notepad": "Notepad",
            "calc": "Calculator",
            "calculator": "Calculator",
            "kalkulator": "Calculator",
            "browser": "Browser",
            "chrome": "Google Chrome",
            "edge": "Microsoft Edge",
            "settings": "Settings",
            "pengaturan": "Settings",
            "setelan": "Settings",
            "hoyolab": "HoYoPlay",
            "hoyoplay": "HoYoPlay",
            "explorer": "Windows Explorer",
        }
        for kw, app_name in app_keywords.items():
            if kw in lower_target:
                entities.append(CanonicalEntity(
                    name=app_name,
                    entity_type="application",
                ))

        return entities

    def _extract_constraints(self, text: str) -> List[str]:
        """Extracts operational constraints like path destinations, limits, flags."""
        constraints: List[str] = []
        lower = text.lower()

        # Destination constraint (e.g. "... taruh di research", "... into folder ...")
        dest_match = re.search(r"(?:taruh\s+di|simpan\s+di|masukkan\s+ke|into|to|in)\s+([A-Za-z0-9_\-/]+)", lower)
        if dest_match:
            constraints.append(f"destination:{dest_match.group(1)}")

        return constraints
