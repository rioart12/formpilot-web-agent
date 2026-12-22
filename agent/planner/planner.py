"""
Long-horizon task planner and decomposition engine for PCA.
Decomposes complex multi-action instructions into structured ExecutionPlans
with preserved dependencies, conditions, and contextual reference bindings.
"""

import logging
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

from agent.language.fast_path import FastPathRouter
from agent.language.llm_router import RouteType, SmartLLMRouter
from agent.language.models import CanonicalIntent
from agent.llm_gateway.models import LLMRequest
from agent.orchestrator.artifact_bus import ArtifactBus
from agent.planner.models import (
    ExecutionPlan,
    PlanCondition,
    PlanStep,
    PlanStepState,
)

logger = logging.getLogger("PCA.LongHorizonPlanner")


class ContextReferenceResolver:
    """Resolves deictic and anaphoric references across subtasks."""

    @staticmethod
    def resolve_reference(
        target: Optional[str],
        prior_steps: List[PlanStep],
        bus: Optional[ArtifactBus] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Optional[str], Optional[int], Dict[str, Any]]:
        """
        Resolves phrases like 'file tadi', 'hasil pertama', 'folder tersebut'.
        Returns (resolved_target, source_step_id, extra_params).
        """
        if not target:
            return None, None, {}

        t_lower = target.lower().strip()
        extra_params: Dict[str, Any] = {}

        # 1. Search result references: 'hasil pertama', 'hasil kedua'
        if "hasil pertama" in t_lower or "hasil ke-1" in t_lower or "first result" in t_lower:
            search_step_id = None
            for s in reversed(prior_steps):
                if s.intent in ("SEARCH", "FIND") or s.capability == "browser":
                    search_step_id = s.id
                    break
            extra_params["result_index"] = 0
            return "search_result_0", search_step_id, extra_params

        if "hasil kedua" in t_lower or "hasil ke-2" in t_lower or "second result" in t_lower:
            search_step_id = None
            for s in reversed(prior_steps):
                if s.intent in ("SEARCH", "FIND") or s.capability == "browser":
                    search_step_id = s.id
                    break
            extra_params["result_index"] = 1
            return "search_result_1", search_step_id, extra_params

        # 2. File references: 'file tadi', 'yang tadi', 'file tersebut', 'file itu', 'dokumen tersebut'
        file_markers = [
            "file tadi", "yang tadi", "download tadi", "download terakhir",
            "file barusan", "file-nya", "file tersebut", "file itu",
            "dokumen tersebut", "dokumen tadi", "dokumen itu",
        ]
        if any(ref in t_lower for ref in file_markers):
            # Find the most recent file producing/referencing step (download, create, search, find)
            source_step_id = None
            resolved_path = None
            for s in reversed(prior_steps):
                if (
                    s.intent in ("DOWNLOAD", "CREATE", "WRITE", "SEARCH", "FIND")
                    or "download" in s.action
                    or "search" in s.action
                    or "find" in s.action
                    or s.capability == "filesystem"
                ):
                    source_step_id = s.id
                    if s.intent in ("SEARCH", "FIND") or s.action in ("search", "find", "search_files"):
                        resolved_path = (
                            s.parameters.get("pattern")
                            or s.parameters.get("query")
                            or s.parameters.get("filename")
                            or s.target
                        )
                    else:
                        resolved_path = (
                            s.parameters.get("filename")
                            or s.parameters.get("path")
                            or s.parameters.get("pattern")
                            or s.parameters.get("query")
                            or s.target
                        )
                    break

            if not resolved_path and bus and bus.has("last.downloaded_file"):
                resolved_path = str(bus.retrieve("last.downloaded_file"))
            elif not resolved_path and bus and bus.has("last.path"):
                resolved_path = str(bus.retrieve("last.path"))
            elif not resolved_path and context and context.get("last_downloaded_file"):
                resolved_path = str(context.get("last_downloaded_file"))

            return resolved_path or target, source_step_id, extra_params

        # 3. Folder references: 'folder tersebut', 'ke situ', 'folder tadi'
        if any(ref in t_lower for ref in ["folder tersebut", "folder tadi", "ke situ", "di situ", "ke sana"]):
            source_step_id = None
            resolved_folder = None
            for s in reversed(prior_steps):
                if s.intent in ("CREATE", "CHECK") and s.parameters.get("type") in ("directory", "folder"):
                    source_step_id = s.id
                    resolved_folder = s.target or s.parameters.get("path")
                    break
                if s.capability == "filesystem" and s.action in ("create_dir", "mkdir"):
                    source_step_id = s.id
                    resolved_folder = s.target or s.parameters.get("path")
                    break

            if not resolved_folder and bus and bus.has("last.directory"):
                resolved_folder = str(bus.retrieve("last.directory"))
            elif not resolved_folder and bus and bus.has("last.path"):
                resolved_folder = str(bus.retrieve("last.path"))
            elif not resolved_folder and context and context.get("last_directory"):
                resolved_folder = str(context.get("last_directory"))

            return resolved_folder or target, source_step_id, extra_params

        return target, None, extra_params


class ConditionEvaluator:
    """Evaluates prerequisites before step execution."""

    @staticmethod
    def evaluate(
        condition: Optional[PlanCondition],
        workspace_root: Optional[Path] = None,
    ) -> Tuple[bool, str]:
        """
        Determines whether the conditional action should execute.
        Returns (should_execute, reason).
        """
        if not condition:
            return True, "No condition specified."

        root = workspace_root or Path.cwd()
        target = condition.target.strip()

        if condition.check in ("not_exists", "not_exist"):
            # Execute prerequisite if target does NOT exist
            target_path = Path(target)
            if not target_path.is_absolute():
                target_path = root / target_path

            exists = target_path.exists()
            if condition.negated:
                exists = not exists

            if exists:
                return False, f"Target '{target}' already exists; prerequisite skipped."
            return True, f"Target '{target}' does not exist; prerequisite execution required."

        if condition.check in ("exists", "exist"):
            # Execute prerequisite if target DOES exist
            target_path = Path(target)
            if not target_path.is_absolute():
                target_path = root / target_path

            exists = target_path.exists()
            if condition.negated:
                exists = not exists

            if exists:
                return True, f"Target '{target}' exists; proceeding."
            return False, f"Target '{target}' does not exist; skipping conditional action."

        if condition.check in ("not_running", "is_not_running"):
            # Check if process is running
            import psutil
            app_lower = target.lower()
            is_running = False
            for proc in psutil.process_iter(["name"]):
                try:
                    pname = (proc.info.get("name") or "").lower()
                    if app_lower in pname or pname.startswith(app_lower):
                        is_running = True
                        break
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass

            if is_running:
                return False, f"Application '{target}' is already running; launch skipped."
            return True, f"Application '{target}' is not running; launch required."

        return True, "Default pass for condition."


class LongHorizonPlanner:
    """
    Decomposes natural language requests into structured execution plans.
    Maintains sequential dependencies, condition prerequisites, and artifact passing.
    """

    # Clause boundary pattern matching Indonesian and English sequencing conjunctions
    CONJUNCTION_PATTERN = re.compile(
        r"(?:,\s*(?:lalu|terus|trus|kemudian|setelah\s+itu|habis\s+itu|dan|trs|abis\s+itu)\s+)"
        r"|(?:\s+(?:lalu|terus|trus|kemudian|setelah\s+itu|habis\s+itu|trs|abis\s+itu)\s+)"
        r"|(?:\s+then\s+|\s+and\s+then\s+|\s+after\s+that\s+)"
        r"|(?:\s+dan\s+(?=buka|cari|download|simpan|pindahkan|rename|ganti|buat|cek|jalankan|tulis|ketik|write|open|search|save|move|run|execute))"
        r"|(?:\s+and\s+(?=open|search|download|save|move|rename|create|check|run|write|execute))"
        r"|(?<=[a-zA-Z0-9_\-\.\'\"]),\s+(?=(?:buka|cari|download|simpan|pindahkan|rename|ganti|buat|cek|jalankan|tulis|ketik|write|open|search|save|move|create|check|run|execute)\b)",
        re.IGNORECASE,
    )

    def __init__(
        self,
        router: Optional[Any] = None,
        gateway: Optional[Any] = None,
    ) -> None:
        self.router = router or SmartLLMRouter()
        self.gateway = gateway

    def plan(
        self,
        user_input: str,
        context: Optional[Dict[str, Any]] = None,
        workspace_root: Optional[Path] = None,
    ) -> ExecutionPlan:
        """
        Decomposes a user instruction into a sequential ExecutionPlan.
        """
        raw = user_input.strip()
        if not raw:
            return ExecutionPlan(goal="Empty task", steps=[])

        # Step 0: Smart routing check (FastPath / Deterministic / LLM)
        normalized_text = raw
        if hasattr(self.router, "route"):
            decision = self.router.route(raw)
            normalized_text = decision.normalized_input
            if context is not None:
                context["routing"] = decision.to_dict()

            # Route 1: FASTPATH
            if decision.route == RouteType.FASTPATH:
                fast_steps = self._parse_clause(
                    clause_text=normalized_text,
                    start_id=1,
                    prior_steps=[],
                    context=context,
                )
                return ExecutionPlan(goal=user_input, steps=fast_steps, raw_instruction=user_input)

            # Route 2: LLM Gateway (if active and available)
            if decision.route == RouteType.LLM and self.gateway and self.gateway.is_available():
                try:
                    import asyncio
                    req = LLMRequest(user_prompt=normalized_text, context=context or {})
                    llm_resp = None
                    try:
                        loop = asyncio.get_event_loop()
                        if loop.is_running():
                            import concurrent.futures
                            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                                llm_resp = pool.submit(lambda: asyncio.run(self.gateway.plan_task(req))).result(timeout=10.0)
                        else:
                            llm_resp = loop.run_until_complete(self.gateway.plan_task(req))
                    except Exception:
                        llm_resp = asyncio.run(self.gateway.plan_task(req))

                    if llm_resp and llm_resp.success and llm_resp.plan:
                        plan_out = llm_resp.plan
                        llm_steps: List[PlanStep] = []
                        for s in plan_out.subtasks:
                            llm_steps.append(
                                PlanStep(
                                    id=s.id,
                                    description=s.description,
                                    intent=s.action.upper(),
                                    capability=s.capability,
                                    action=s.action,
                                    target=s.target,
                                    parameters=s.parameters,
                                    depends_on=s.depends_on,
                                    verification_required=True,
                                )
                            )
                        if llm_steps:
                            logger.info("Executed plan generated by LLM Gateway (%s)", getattr(self.gateway, "mode", "unknown"))
                            return ExecutionPlan(
                                goal=plan_out.user_goal or user_input,
                                steps=llm_steps,
                                raw_instruction=user_input,
                            )
                except Exception as exc:
                    logger.warning("LLM Gateway plan failed: %s. Falling back to deterministic planner.", exc)

        # Step 1: Split into atomic clauses using normalized text
        clauses = self._split_into_clauses(normalized_text)

        # Step 2: Build steps from clauses
        steps: List[PlanStep] = []
        step_id_counter = 1

        for idx, clause in enumerate(clauses):
            clause_clean = clause.strip().rstrip(".,")
            if not clause_clean:
                continue

            parsed_steps = self._parse_clause(
                clause_text=clause_clean,
                start_id=step_id_counter,
                prior_steps=steps,
                context=context,
            )
            for st in parsed_steps:
                steps.append(st)
                step_id_counter += 1

        # Step 3: Link dependencies sequentially if not already set
        for i in range(1, len(steps)):
            if not steps[i].depends_on:
                steps[i].depends_on = [steps[i - 1].id]

        return ExecutionPlan(
            goal=user_input,
            steps=steps,
        )

    def _split_into_clauses(self, text: str) -> List[str]:
        """Splits multi-action text into distinct ordered clauses."""
        parts = self.CONJUNCTION_PATTERN.split(text)
        results = []
        for p in parts:
            if not p:
                continue
            cleaned = p.strip()
            if cleaned:
                results.append(cleaned)
        return results if results else [text]

    def _parse_clause(
        self,
        clause_text: str,
        start_id: int,
        prior_steps: List[PlanStep],
        context: Optional[Dict[str, Any]] = None,
    ) -> List[PlanStep]:
        """Parses an individual clause into one or more plan steps."""
        lower = clause_text.lower().strip()

        # Check for conditional clause: e.g. 'buat folder X kalau belum ada' or 'kalau folder X belum ada, buat dulu'
        m_cond_folder = re.search(
            r"(?:kalau|jika|if)\s+(?:folder\s+)?([a-zA-Z0-9_\-\./\\]+)\s+(?:belum\s+ada|not\s+exist)",
            lower,
        )
        m_post_cond = re.search(
            r"(?:buat|create)\s+(?:folder\s+)?([a-zA-Z0-9_\-\./\\]+)\s+(?:kalau|jika|if)\s+(?:belum\s+ada|not\s+exist)",
            lower,
        )

        if m_post_cond:
            folder_name = m_post_cond.group(1).strip()
            cond = PlanCondition(check="not_exists", target_type="directory", target=folder_name)
            step = PlanStep(
                id=start_id,
                description=f"Create folder '{folder_name}' if not exists",
                intent="CREATE",
                capability="filesystem",
                action="create_dir",
                target=folder_name,
                parameters={"path": folder_name, "type": "directory"},
                condition=cond,
                verification_required=True,
            )
            return [step]

        if m_cond_folder and any(w in lower for w in ["buat", "create"]):
            folder_name = m_cond_folder.group(1).strip()
            cond = PlanCondition(check="not_exists", target_type="directory", target=folder_name)
            step = PlanStep(
                id=start_id,
                description=f"Create folder '{folder_name}' if not exists",
                intent="CREATE",
                capability="filesystem",
                action="create_dir",
                target=folder_name,
                parameters={"path": folder_name, "type": "directory"},
                condition=cond,
                verification_required=True,
            )
            return [step]

        # Check conditional browser/app: e.g. 'if chrome is not open, open it first'
        m_cond_app = re.search(
            r"(?:if|kalau|jika)\s+([a-zA-Z0-9_\-]+)\s+(?:is\s+not\s+open|belum\s+buka|belum\s+dibuka)",
            lower,
        )
        if m_cond_app and any(w in lower for w in ["open", "buka"]):
            app_name = m_cond_app.group(1).strip()
            cond = PlanCondition(check="not_running", target_type="application", target=app_name)
            step = PlanStep(
                id=start_id,
                description=f"Open {app_name} if not running",
                intent="OPEN",
                capability="desktop_app",
                action="launch",
                target=app_name,
                parameters={"application": app_name},
                condition=cond,
                verification_required=True,
            )
            return [step]

        # 0d. Check or Open File Explorer / Folder
        # E.g. 'cek file explorer di folder Downloads', 'buka file explorer', 'buka folder Downloads', 'open Downloads folder'
        is_explorer_or_folder = (
            bool(re.search(r"\b(?:file\s+explorer|explorer)\b", lower))
            or bool(re.search(r"\b(?:folder|direktori|directory)\s+([a-zA-Z0-9_\-\./\\]+)\b", lower))
            or bool(re.search(r"\b([a-zA-Z0-9_\-\./\\]+)\s+(?:folder|direktori|directory)\b", lower))
        )
        has_open_check_verb = bool(re.search(r"^(?:buka|bukain|open|launch|start|jalankan|cek|check|lihat|tampilkan)\b", lower))
        if is_explorer_or_folder and has_open_check_verb and not any(w in lower for w in ["buat", "create", "mkdir", "hapus", "delete"]):
            folder_m = re.search(r"(?:di\s+folder\s+|in\s+folder\s+|folder\s+|di\s+|in\s+)([a-zA-Z0-9_\-\.]+)", lower)
            folder_name = folder_m.group(1).strip() if folder_m else None
            if not folder_name:
                folder_m2 = re.search(r"\b([a-zA-Z0-9_\-\.]+)\s+(?:folder|direktori)\b", lower)
                folder_name = folder_m2.group(1).strip() if folder_m2 else None

            if folder_name and folder_name.lower() in ("file", "files", "explorer"):
                folder_name = None

            desc = f"Open File Explorer in '{folder_name.title()}'" if folder_name else "Open File Explorer"
            exp_params = {"application": "explorer", "target": "explorer"}
            if folder_name:
                exp_params["folder"] = folder_name
                exp_params["path"] = folder_name
            return [
                PlanStep(
                    id=start_id,
                    description=desc,
                    intent="OPEN",
                    capability="desktop_app",
                    action="launch",
                    target="explorer",
                    parameters=exp_params,
                    verification_required=True,
                )
            ]

        # 1. Desktop App Launch or Terminal Command
        # E.g. 'buka chrome', 'open notepad', 'launch calculator', 'jalankan git --version di terminal'
        m_app = re.match(r"^(?:buka|bukain|open|launch|start|jalankan)\s+([a-zA-Z0-9_\-\.\s]+)$", lower)
        if m_app:
            target_raw = m_app.group(1).strip()

            # If target specifies 'di terminal' or CLI command, route to terminal capability
            m_term = re.search(r"^(.*?)\s+(?:di|in)\s+terminal$", target_raw, re.IGNORECASE)
            is_cli_cmd = bool(m_term) or any(target_raw.lower().startswith(c) for c in ["git ", "python ", "pip ", "npm ", "pytest", "curl "]) or " --" in target_raw
            if is_cli_cmd:
                cmd_raw = m_term.group(1).strip() if m_term else target_raw
                return [
                    PlanStep(
                        id=start_id,
                        description=f"Run command '{cmd_raw}'",
                        intent="EXECUTE",
                        capability="terminal",
                        action="execute_command",
                        target=cmd_raw,
                        parameters={"command": cmd_raw, "raw": cmd_raw},
                        verification_required=True,
                    )
                ]

            # Extract browser profile if specified (e.g. 'chrome dengan profile UPI')
            prof_match = re.search(r"^(.*?)\s+(?:dengan\s+profile|gunakan\s+profile|pakai\s+profile|with\s+profile|profile)\s+([a-zA-Z0-9_\-]+)$", target_raw, re.IGNORECASE)
            profile_name = None
            if prof_match:
                target_raw = prof_match.group(1).strip()
                profile_name = prof_match.group(2).strip()

            # If browser with profile requested: route to browser launch_profile
            if target_raw.lower() in ("chrome", "google chrome", "msedge", "edge", "browser") and profile_name:
                return [
                    PlanStep(
                        id=start_id,
                        description=f"Launch browser with profile '{profile_name}'",
                        intent="OPEN",
                        capability="browser",
                        action="launch_profile",
                        target=target_raw,
                        parameters={"application": target_raw, "profile": profile_name, "profile_name": profile_name},
                        verification_required=True,
                    )
                ]

            # If target looks like a URL, domain, or known search engine/website: route to browser navigation
            is_known_web = target_raw.lower() in ("google", "google.com", "bing", "yahoo", "youtube", "github")
            if is_known_web or re.match(r"^(?:https?://|www\.|[a-zA-Z0-9_\-]+\.(?:com|org|net|io|edu|gov|ai|co\.id))", target_raw):
                if is_known_web and not target_raw.endswith(".com"):
                    url = f"https://{target_raw.lower()}.com"
                else:
                    url = target_raw if target_raw.startswith("http") else f"https://{target_raw}"
                return [
                    PlanStep(
                        id=start_id,
                        description=f"Navigate browser to {url}",
                        intent="NAVIGATE",
                        capability="browser",
                        action="navigate",
                        target=url,
                        parameters={"url": url},
                        verification_required=True,
                    )
                ]

            # If target is search result (browser)
            if "hasil" in target_raw or "result" in target_raw:
                resolved_target, src_id, extra = ContextReferenceResolver.resolve_reference(
                    target_raw, prior_steps, context=context
                )
                deps = [src_id] if src_id else []
                return [
                    PlanStep(
                        id=start_id,
                        description=f"Open {target_raw}",
                        intent="OPEN",
                        capability="browser",
                        action="select_result",
                        target=resolved_target,
                        parameters=extra,
                        depends_on=deps,
                        verification_required=True,
                    )
                ]

            # If target is a file or file reference: 'file tersebut', 'file tadi', 'file po1.pdf', 'po1.pdf'
            file_markers = [
                "file tersebut", "file tadi", "file-nya", "file itu",
                "dokumen tersebut", "dokumen tadi", "dokumen itu",
            ]
            is_file_ref = any(m in target_raw.lower() for m in file_markers)
            has_file_ext = bool(re.search(r"\.[a-zA-Z0-9]{2,5}$", target_raw)) and not any(target_raw.lower().endswith(ext) for ext in [".exe", ".cmd", ".bat"])
            is_file_kw = target_raw.lower().startswith("file ") or target_raw.lower().startswith("dokumen ")

            if is_file_ref or has_file_ext or is_file_kw:
                resolved_target, src_id, extra = ContextReferenceResolver.resolve_reference(
                    target_raw, prior_steps, context=context
                )
                if not resolved_target or resolved_target == target_raw:
                    cleaned_target = re.sub(r"^(?:file|dokumen)\s+", "", target_raw, flags=re.IGNORECASE).strip()
                    res_c, c_id, extra_c = ContextReferenceResolver.resolve_reference(
                        cleaned_target, prior_steps, context=context
                    )
                    if res_c and res_c != cleaned_target:
                        resolved_target = res_c
                        src_id = c_id
                        extra = extra_c
                    else:
                        resolved_target = cleaned_target

                final_target = resolved_target or target_raw
                deps = [src_id] if src_id else []
                return [
                    PlanStep(
                        id=start_id,
                        description=f"Open file '{final_target}'",
                        intent="OPEN",
                        capability="filesystem",
                        action="open_file",
                        target=final_target,
                        parameters={"file": final_target, "path": final_target, "target": final_target},
                        depends_on=deps,
                        verification_required=True,
                    )
                ]

            app_params = {"application": target_raw}
            if profile_name:
                app_params["profile"] = profile_name
                app_params["profile_name"] = profile_name
            return [
                PlanStep(
                    id=start_id,
                    description=f"Open {target_raw.title()}",
                    intent="OPEN",
                    capability="desktop_app",
                    action="launch",
                    target=target_raw,
                    parameters=app_params,
                    verification_required=True,
                )
            ]

        # 2. Browser Navigation
        # E.g. 'buka google.com', 'navigate to https://...'
        if any(w in lower for w in ["google.com", "http://", "https://", "www."]):
            m_url = re.search(r"(?:https?://[^\s\'\"<>]+|www\.[^\s\'\"<>]+|[a-zA-Z0-9_\-]+\.(?:com|org|net|io|ai))", lower)
            target_url = m_url.group(0) if m_url else "https://google.com"
            if not target_url.startswith("http"):
                target_url = "https://" + target_url
            return [
                PlanStep(
                    id=start_id,
                    description=f"Navigate to {target_url}",
                    intent="NAVIGATE",
                    capability="browser",
                    action="navigate",
                    target=target_url,
                    parameters={"url": target_url},
                    verification_required=True,
                )
            ]

        # 3. Search Query
        # E.g. 'cari berita AI', 'cari paper tentang Graph RAG network security', 'search AI', 'find all test_*.py files'
        m_search = re.match(r"^(?:cari|carikan|search|find)\s+(?:all\s+)?(?:paper\s+tentang|artikel\s+tentang|jurnal\s+tentang|tentang\s+)?(.+)$", lower)
        if m_search:
            query = m_search.group(1).strip()
            # If query is asking to find local files or patterns: route to filesystem
            if any(ext in query for ext in [".pdf", ".txt", ".md", ".json", ".py", ".csv", "*"]) or "file" in query or "folder" in query:
                q_file = query.replace("files", "").replace("file", "").strip()
                q_pattern = (context or {}).get("query") or q_file
                q_path = (context or {}).get("path", ".")
                return [
                    PlanStep(
                        id=start_id,
                        description=f"Search filesystem for '{q_pattern}'",
                        intent="SEARCH",
                        capability="filesystem",
                        action="search",
                        target=q_pattern,
                        parameters={"query": q_pattern, "path": q_path},
                        verification_required=True,
                    )
                ]

            return [
                PlanStep(
                    id=start_id,
                    description=f"Search for '{query}'",
                    intent="SEARCH",
                    capability="browser",
                    action="search",
                    target=query,
                    parameters={"query": query},
                    verification_required=True,
                )
            ]

        # 4. Browser Download
        # E.g. 'download PDF-nya', 'download PDF', 'download file'
        is_folder_or_path = bool(re.search(r"(?:folder|direktori|directory|path|di|ke|dalam)\s+(?:folder\s+)?downloads?\b|\bdownloads?\s+(?:folder|direktori)\b", lower))
        is_explorer = any(k in lower for k in ["explorer", "file explorer", "berkas", "file manager"])
        if ("download" in lower or "unduh" in lower) and not is_folder_or_path and not is_explorer:
            # Check target format
            target_format = "pdf" if "pdf" in lower else "file"
            return [
                PlanStep(
                    id=start_id,
                    description=f"Download {target_format.upper()}",
                    intent="DOWNLOAD",
                    capability="browser",
                    action="download",
                    target=target_format,
                    parameters={"format": target_format},
                    verification_required=True,
                )
            ]

        # 5. Rename File
        # E.g. 'rename menjadi ai-report.pdf', 'rename file-nya', 'rename jadi final.pdf', 'ubah nama menjadi graph_rag_review.pdf'
        m_rename = re.search(r"(?:rename|ganti\s+nama|ubah\s+nama)(?:\s+(?:file\s+)?(?!(?:menjadi|jadi|to)\b)([a-zA-Z0-9_\-\.]+))?\s+(?:menjadi|jadi|to)\s+([a-zA-Z0-9_\-\.]+)", clause_text, re.IGNORECASE)
        if m_rename:
            src_candidate = m_rename.group(1).strip() if m_rename.group(1) else None
            new_name = m_rename.group(2).strip()
            if src_candidate and src_candidate.lower() not in ("tadi", "file-nya", "nya", "itu", "tersebut"):
                resolved_target = src_candidate
                src_id = None
                extra = {}
            else:
                resolved_target, src_id, extra = ContextReferenceResolver.resolve_reference(
                    "file tadi", prior_steps, context=context
                )
            deps = [src_id] if src_id else []
            return [
                PlanStep(
                    id=start_id,
                    description=f"Rename file to '{new_name}'",
                    intent="RENAME",
                    capability="filesystem",
                    action="rename",
                    target=new_name,
                    parameters={"new_name": new_name, "destination": new_name, "dst": new_name, "source": resolved_target, "path": resolved_target, **extra},
                    depends_on=deps,
                    verification_required=True,
                )
            ]

        # 6a. Write / Save notes or content to file
        # E.g. 'save notes to file.txt', 'write text to file.txt', 'simpan catatan ke file.txt', 'tulis halo dari PCA'
        m_write_content = re.search(r"^(?:tulis|ketik|write)\s+(?:pesan\s+|catatan\s+|teks\s+|text\s+)?(.+?)(?:\s+(?:ke|di|into|to)\s+(?:file\s+)?([a-zA-Z0-9_\-\./\\]+))?$", clause_text, re.IGNORECASE)
        m_write = re.search(r"(?:simpan|save)\s+(?:notes|catatan|text|[a-zA-Z0-9_\-\.]+)?(?:\s+(?:ke|to|into)\s+([a-zA-Z0-9_\-\./\\]+))?", clause_text, re.IGNORECASE)
        if m_write_content and not any(w in lower for w in ["simpan ke", "pindahkan ke"]):
            content = m_write_content.group(1).strip().strip("'\"")
            target_path = (m_write_content.group(2) or "notes.txt").strip()
            return [
                PlanStep(
                    id=start_id,
                    description=f"Write '{content}' to {target_path}",
                    intent="WRITE",
                    capability="filesystem",
                    action="write",
                    target=target_path,
                    parameters={"path": target_path, "content": content},
                    verification_required=True,
                )
            ]
        elif m_write and (m_write.group(1) or any(w in lower for w in ["catatan", "notes"])):
            target_path = (m_write.group(1) or "notes.txt").strip()
            if any(target_path.endswith(ext) for ext in [".txt", ".md", ".json", ".csv", ".log", ".py", ".pdf", ".html", ".xml"]) or not ("folder" in clause_text.lower() or "/" in target_path or "\\" in target_path):
                return [
                    PlanStep(
                        id=start_id,
                        description=f"Save notes to '{target_path}'",
                        intent="WRITE",
                        capability="filesystem",
                        action="write",
                        target=target_path,
                        parameters={"path": target_path, "content": (context or {}).get("content", "")},
                        verification_required=True,
                    )
                ]

        # 6b. Move / Save File
        # E.g. 'simpan ke folder Research/AI', 'pindahkan file tadi ke folder tersebut', 'save to Research/AI'
        m_move = re.search(r"(?:simpan|pindahkan|move|save)\s+(?:file\s+tadi|file-nya|file\s+([a-zA-Z0-9_\-\.]+)|([a-zA-Z0-9_\-\.]+))?\s*(?:ke|to|into)\s+(?:folder\s+)?([a-zA-Z0-9_\-\./\\]+)", clause_text, re.IGNORECASE)
        if m_move:
            explicit_file = m_move.group(1) or m_move.group(2)
            dest_dir = m_move.group(3).strip().rstrip(".")
            resolved_dest, dest_src_id, extra_dest = ContextReferenceResolver.resolve_reference(
                dest_dir, prior_steps, context=context
            )
            resolved_file, file_src_id, extra_file = ContextReferenceResolver.resolve_reference(
                explicit_file or "file tadi", prior_steps, context=context
            )
            deps = [s for s in [file_src_id, dest_src_id] if s]
            return [
                PlanStep(
                    id=start_id,
                    description=f"Move file to '{resolved_dest or dest_dir}'",
                    intent="MOVE",
                    capability="filesystem",
                    action="move",
                    target=resolved_dest or dest_dir,
                    parameters={"destination": resolved_dest or dest_dir, "source": resolved_file or explicit_file, **extra_dest, **extra_file},
                    depends_on=deps,
                    verification_required=True,
                )
            ]

        # 6c. Create File
        # E.g. 'buat file workspace_summary.txt', 'create file config.json', 'touch index.html'
        m_create_file = re.search(r"(?:buat\s+file|bkin\s+file|create\s+file|touch)\s+([a-zA-Z0-9_\-\./\\]+)", clause_text, re.IGNORECASE)
        if m_create_file:
            fname = m_create_file.group(1).strip()
            return [
                PlanStep(
                    id=start_id,
                    description=f"Create file '{fname}'",
                    intent="CREATE_FILE",
                    capability="filesystem",
                    action="write",
                    target=fname,
                    parameters={"path": fname, "content": (context or {}).get("content", "")},
                    verification_required=True,
                )
            ]

        # 7. Create Folder
        # E.g. 'buat folder demo_project', 'buat folder project-test di Desktop', 'create directory Research'
        m_create_dir = re.search(r"(?:buat\s+folder|mkdir|create\s+directory|create\s+folder)\s+([a-zA-Z0-9_\-\.]+)(?:\s+(?:di|in)\s+([a-zA-Z0-9_\-\./\\]+))?", clause_text, re.IGNORECASE)
        if m_create_dir:
            folder_name = m_create_dir.group(1).strip()
            folder_loc = m_create_dir.group(2).strip() if m_create_dir.group(2) else None
            folder_path = f"{folder_loc}/{folder_name}" if folder_loc else folder_name
            return [
                PlanStep(
                    id=start_id,
                    description=f"Create folder '{folder_name}'" + (f" in {folder_loc}" if folder_loc else ""),
                    intent="CREATE",
                    capability="filesystem",
                    action="create_dir",
                    target=folder_path,
                    parameters={"path": folder_path, "type": "directory"},
                    verification_required=True,
                )
            ]

        # 7b. Read File
        # E.g. 'baca isi file config.json', 'baca file config.json', 'read config.json'
        m_read = re.search(r"(?:baca|read)\s+(?:isi\s+)?(?:file\s+)?([a-zA-Z0-9_\-\./\\]+)", clause_text, re.IGNORECASE)
        if m_read:
            file_to_read = m_read.group(1).strip()
            return [
                PlanStep(
                    id=start_id,
                    description=f"Read file '{file_to_read}'",
                    intent="READ",
                    capability="filesystem",
                    action="read",
                    target=file_to_read,
                    parameters={"path": file_to_read, "target": file_to_read},
                    verification_required=True,
                )
            ]

        # 8. Check Status or Command Execution
        # E.g. 'cek python', 'check git status', 'cek git'
        m_check = re.search(r"(?:cek|check|status)\s+([a-zA-Z0-9_\-\s]+)", lower)
        if m_check:
            item = m_check.group(1).strip()
            if "python" in item:
                cmd = ["python", "--version"]
            elif "git" in item:
                cmd = ["git", "--version"]
            elif any(w in item for w in ["folder kerja", "working directory", "pwd"]):
                cmd = ["cmd.exe", "/c", "cd"] if sys.platform == "win32" else ["pwd"]
            else:
                cmd = item.split()
            return [
                PlanStep(
                    id=start_id,
                    description=f"Check {item}",
                    intent="CHECK",
                    capability="terminal",
                    action="execute_command",
                    target=item,
                    parameters={"command": cmd},
                    verification_required=True,
                )
            ]

        # 8b. Run command / test execution
        # E.g. 'run pytest on them', 'run pytest', 'jalankan test'
        m_run = re.search(r"^(?:run|jalankan|execute)\s+(.+)$", lower)
        if m_run or "pytest" in lower:
            target_cmd = m_run.group(1).strip() if m_run else lower
            import sys
            cmd = None
            if context and context.get("command"):
                cmd = context["command"]
            elif "pytest" in target_cmd:
                cmd = [sys.executable, "-m", "pytest"]
            else:
                cmd = target_cmd.split()
            run_params = {"command": cmd}
            if context and context.get("working_directory"):
                run_params["working_directory"] = context["working_directory"]
            return [
                PlanStep(
                    id=start_id,
                    description=f"Run command: {' '.join(cmd) if isinstance(cmd, list) else str(cmd)}",
                    intent="RUN",
                    capability="terminal",
                    action="execute_command",
                    target=str(target_cmd),
                    parameters=run_params,
                    verification_required=True,
                )
            ]

        # Generic fallback step
        return [
            PlanStep(
                id=start_id,
                description=f"Execute: {clause_text}",
                intent="RUN",
                capability="desktop_app" if "open" in lower or "buka" in lower else "terminal",
                action="launch" if "open" in lower or "buka" in lower else "execute_command",
                target=clause_text,
                parameters={"raw": clause_text},
                verification_required=True,
            )
        ]
