"""
Context & Entity Resolver: Resolves references, entities, and user vocabulary.

Resolves:
- Deictic & temporal references ("yang tadi", "yang kemarin")
- Habitual preferences ("yang biasa", "yang biasa buat coding")
- Application resolution via ApplicationResolver with ambiguity detection
- User-specific vocabulary learning as CANDIDATE / INFERRED knowledge
"""

import logging
import os
import re
from typing import Any, Dict, List, Optional

from agent.capabilities.application_resolver import ApplicationResolver
from agent.experience.service import ExperienceService
from agent.language.models import (
    CanonicalEntity,
    CanonicalIntent,
    CanonicalTask,
    ResolutionSource,
)
from agent.user_model.models import (
    KnowledgeCategory,
    KnowledgeItem,
    KnowledgeScope,
    KnowledgeStatus,
)
from agent.user_model.service import UserModelService

logger = logging.getLogger("PCA.ContextEntityResolver")


class ContextEntityResolver:
    """Resolves natural language entities and contextual references against system state."""

    def resolve(
        self,
        task: CanonicalTask,
        context: Optional[Dict[str, Any]] = None,
        user_model: Optional[UserModelService] = None,
        experience_service: Optional[ExperienceService] = None,
        app_resolver: Optional[ApplicationResolver] = None,
    ) -> CanonicalTask:
        """
        Enriches and resolves a CanonicalTask using runtime context, User Model,
        Experience Engine, and Application Resolver.
        """
        ctx = context or {}
        user_prefs = self._get_confirmed_user_preferences(user_model) if user_model else ctx.get("user_profile", {})

        # 1. Resolve User-Specific Vocabulary from User Model
        if task.target and user_model:
            task = self._resolve_user_vocabulary(task, user_model)

        # 2. Resolve Habitual / Preference References ("yang biasa", "yang biasa buat coding")
        if task.references.get("habitual"):
            task = self._resolve_habitual_reference(task, ctx, user_prefs, app_resolver)

        # 3. Resolve Temporal References ("yang tadi", "yang kemarin")
        if task.references.get("temporal"):
            task = self._resolve_temporal_reference(task, ctx, experience_service)

        # 4. Resolve Possessive References ("repo gue", "folder gue")
        if task.references.get("ownership") == "user" and task.target:
            task = self._resolve_ownership_reference(task, ctx)

        # Contextual alternates ("yang satunya", "yang sebelumnya")
        tgt_clean = (task.target or "").lower().strip()
        if tgt_clean in ("yang satunya", "satunya"):
            candidates = ctx.get("candidates", [])
            last_t = ctx.get("last_target")
            alt = [c for c in candidates if c != last_t]
            if alt:
                task.target = alt[0]
                task.ambiguity = False
                task.resolution_source = ResolutionSource.CONTEXTUAL.value
                task.confidence = 0.95
        elif tgt_clean in ("yang sebelumnya", "sebelumnya"):
            history = ctx.get("history_targets", [])
            if len(history) >= 2:
                task.target = history[0]
                task.ambiguity = False
                task.resolution_source = ResolutionSource.CONTEXTUAL.value
                task.confidence = 0.95
            elif history:
                task.target = history[0]
                task.ambiguity = False
                task.resolution_source = ResolutionSource.CONTEXTUAL.value
                task.confidence = 0.95

        # 5. Resolve Application, Web, and Filesystem Entities
        if task.target and not task.ambiguity:
            task = self._resolve_target_entity(task, ctx, user_prefs, app_resolver)

        return task

    def _resolve_user_vocabulary(self, task: CanonicalTask, user_model: UserModelService) -> CanonicalTask:
        """Checks if target matches a confirmed user-specific phrase or synonym."""
        target_lower = (task.target or "").lower().strip()
        items = user_model.list_items(status=KnowledgeStatus.CONFIRMED)
        for item in items:
            key_clean = item.key.lower().replace("phrase:", "").strip()
            if target_lower == key_clean:
                val_str = str(item.value)
                task.target = val_str
                task.resolution_source = ResolutionSource.USER_MODEL.value
                task.confidence = min(1.0, task.confidence + 0.1)
                if any(val_str.lower().endswith(ext) for ext in [".txt", ".docx", ".doc", ".pdf", ".py", ".csv", ".json", ".log"]):
                    task.entities.append(CanonicalEntity(name=val_str, entity_type="file", resolved_value=val_str))
                elif val_str.startswith("http://") or val_str.startswith("https://"):
                    task.entities.append(CanonicalEntity(name=val_str, entity_type="website", resolved_value=val_str))
                elif val_str.startswith("ssh ") or any(val_str.startswith(cmd) for cmd in ["pytest", "python", "git"]):
                    task.entities.append(CanonicalEntity(name=val_str, entity_type="command", resolved_value=val_str))
                break
        return task

    def _resolve_habitual_reference(
        self,
        task: CanonicalTask,
        context: Dict[str, Any],
        user_prefs: Dict[str, Any],
        app_resolver: Optional[ApplicationResolver],
    ) -> CanonicalTask:
        """Resolves 'yang biasa' using confirmed user preferences or triggers ambiguity."""
        domain = task.references.get("domain", "")

        # A. Coding / Editor domain ("yang biasa buat coding")
        if domain == "coding" or "coding" in (task.target or ""):
            preferred = (
                user_prefs.get("preferred_text_editor")
                or user_prefs.get("text_editor")
                or user_prefs.get("editor")
                or user_prefs.get("coding_editor")
                or context.get("preferred_text_editor")
                or context.get("editor")
            )
            if preferred:
                task.target = str(preferred)
                task.ambiguity = False
                task.resolution_source = ResolutionSource.USER_MODEL.value
                task.confidence = 0.95
                return task

            # If no confirmed preference, check if app_resolver has candidates
            if app_resolver:
                candidates = app_resolver.search("editor") or app_resolver.search("code")
                if len(candidates) > 1:
                    task.ambiguity = True
                    task.ambiguity_candidates = [c.name for c in candidates]
                    task.confidence = 0.5
                    return task
                elif len(candidates) == 1:
                    task.target = candidates[0].name
                    task.resolution_source = ResolutionSource.APPLICATION_DISCOVERY.value
                    return task

            # Unresolvable habitual reference -> Ambiguous
            task.ambiguity = True
            task.ambiguity_candidates = ["Visual Studio Code", "Notepad"]
            task.confidence = 0.5
            return task

        # B. Browser domain ("yang biasa buat browsing")
        if domain == "browser" or "browser" in (task.target or ""):
            preferred_browser = user_prefs.get("preferred_browser") or user_prefs.get("browser")
            if preferred_browser:
                task.target = str(preferred_browser)
                task.resolution_source = ResolutionSource.USER_MODEL.value
                task.confidence = 0.95
                return task

        # General habitual reference without domain -> Ambiguous
        task.ambiguity = True
        task.confidence = 0.5
        return task

    def _resolve_temporal_reference(
        self,
        task: CanonicalTask,
        context: Dict[str, Any],
        experience_service: Optional[ExperienceService],
    ) -> CanonicalTask:
        """Resolves 'yang tadi' from current context or 'yang kemarin' from Experience Engine."""
        temp_type = task.references.get("temporal")
        tgt_clean = (task.target or "").lower().strip()
        is_bare_deictic = tgt_clean in ("yang tadi", "tadi", "barusan", "recent", "the last one", "yang barusan")

        # Contextual alternates ("yang satunya", "yang sebelumnya")
        if tgt_clean in ("yang satunya", "satunya"):
            candidates = context.get("candidates", [])
            last_t = context.get("last_target")
            alt = [c for c in candidates if c != last_t]
            if alt:
                task.target = alt[0]
                task.ambiguity = False
                task.resolution_source = ResolutionSource.CONTEXTUAL.value
                task.confidence = 0.95
                return task

        if tgt_clean in ("yang sebelumnya", "sebelumnya"):
            history = context.get("history_targets", [])
            if len(history) >= 2:
                task.target = history[0]
                task.ambiguity = False
                task.resolution_source = ResolutionSource.CONTEXTUAL.value
                task.confidence = 0.95
                return task
            elif history:
                task.target = history[0]
                task.ambiguity = False
                task.resolution_source = ResolutionSource.CONTEXTUAL.value
                task.confidence = 0.95
                return task

        # "yang tadi" (recent interaction in current session)
        if temp_type == "previous_interaction":
            recent_target = (
                context.get("last_opened_target")
                or context.get("last_target")
                or context.get("previous_target")
                or context.get("last_application")
            )
            if recent_target:
                task.target = recent_target
                task.resolution_source = ResolutionSource.CONTEXTUAL.value
                task.confidence = 0.9
                if any(recent_target.lower().endswith(ext) for ext in [".docx", ".doc", ".txt", ".py", ".md", ".csv", ".json"]):
                    task.entities.append(CanonicalEntity(name=recent_target, entity_type="file", resolved_value=recent_target))
            else:
                task.ambiguity = True
                task.confidence = 0.5

        # "yang kemarin" (prior interaction in experience store)
        elif temp_type == "previous_session":
            is_bare_yesterday = tgt_clean in ("yang kemarin", "kemarin", "yesterday")
            recent_target = context.get("last_target") or context.get("recent_task")
            if recent_target:
                task.target = recent_target
                task.resolution_source = ResolutionSource.EXPERIENCE.value
                task.confidence = 0.9
                if any(recent_target.lower().endswith(ext) for ext in [".docx", ".doc", ".txt", ".py", ".md", ".csv", ".json"]):
                    task.entities.append(CanonicalEntity(name=recent_target, entity_type="file", resolved_value=recent_target))
            elif experience_service:
                exps = experience_service.list_experiences()
                if exps:
                    # Pick most recent confirmed prior experience
                    recent_exp = exps[-1]
                    task.target = recent_exp.task_description
                    task.resolution_source = ResolutionSource.EXPERIENCE.value
                    task.confidence = 0.85
                elif is_bare_yesterday:
                    task.ambiguity = True
                    task.confidence = 0.5
            elif is_bare_yesterday:
                task.ambiguity = True
                task.confidence = 0.5

        return task

    def _resolve_ownership_reference(self, task: CanonicalTask, context: Dict[str, Any]) -> CanonicalTask:
        """Resolves user possessives like 'repo gue' or 'folder gue'."""
        target_lower = (task.target or "").lower()
        if "repo" in target_lower or "repository" in target_lower:
            user_repo = context.get("user_repo") or context.get("repo_url") or "https://github.com"
            task.target = user_repo
            task.entities.append(CanonicalEntity(name=user_repo, entity_type="repository", resolved_value=user_repo))
        elif ("folder" in target_lower or "direktori" in target_lower) and not any(target_lower.startswith(p) for p in ["file", "berkas", "doc"]):
            folder_clean = re.sub(r"\b(?:folder|direktori|riset|penelitian|saya|gue|gw|my)\b", "", target_lower).strip()
            dest = context.get("research_dir") or context.get("workspace_dir")
            if not dest:
                dest = "folder"
            task.target = dest
            task.entities.append(CanonicalEntity(name=dest, entity_type="folder", resolved_value=dest))
        return task

    def _resolve_target_entity(
        self,
        task: CanonicalTask,
        context: Dict[str, Any],
        user_prefs: Dict[str, Any],
        app_resolver: Optional[ApplicationResolver],
    ) -> CanonicalTask:
        """Resolves application, web, and filesystem entity targets."""
        target = task.target or ""
        lower = target.lower().strip()

        # Filesystem folder / path entities (e.g. "folder download", "folder dokumen", "folder research")
        folder_match = re.search(r"\b(?:folder|direktori|dir)\s+([a-zA-Z0-9_\-\.]+)", lower)
        folder_name = folder_match.group(1) if folder_match else None
        if not folder_name and ("folder" in lower or "direktori" in lower):
            folder_name = re.sub(r"\b(?:folder|direktori|dir)\b", "", lower).strip()

        if folder_name:
            resolved_path = None
            if folder_name in ("download", "downloads", "unduhan"):
                resolved_path = (
                    context.get("download_dir")
                    or context.get("downloads_dir")
                    or user_prefs.get("download_dir")
                    or os.path.expanduser("~/Downloads")
                )
            elif folder_name in ("document", "documents", "dokumen"):
                resolved_path = (
                    context.get("document_dir")
                    or context.get("documents_dir")
                    or user_prefs.get("documents_dir")
                    or os.path.expanduser("~/Documents")
                )
            elif folder_name in ("desktop",):
                resolved_path = (
                    context.get("desktop_dir")
                    or user_prefs.get("desktop_dir")
                    or os.path.expanduser("~/Desktop")
                )
            elif folder_name in ("research", "riset"):
                resolved_path = (
                    context.get("research_dir")
                    or user_prefs.get("research_dir")
                    or "research"
                )
            else:
                resolved_path = (
                    context.get(f"{folder_name}_dir")
                    or user_prefs.get(f"{folder_name}_dir")
                    or folder_name
                )

            # Update existing folder entity if already present, or add one
            existing_folder_entity = next((e for e in task.entities if e.entity_type == "folder"), None)
            if existing_folder_entity:
                existing_folder_entity.resolved_value = resolved_path
            else:
                task.entities.append(CanonicalEntity(
                    name=folder_name,
                    entity_type="folder",
                    resolved_value=resolved_path,
                ))
            if task.resolution_source not in (ResolutionSource.USER_MODEL.value, ResolutionSource.EXPERIENCE.value, ResolutionSource.CONTEXTUAL.value):
                task.resolution_source = ResolutionSource.NORMALIZED.value
            return task

        # Web entities (e.g. "github", "google scholar", "youtube")
        web_map = {
            "github": ("GitHub", "https://github.com"),
            "google scholar": ("Google Scholar", "https://scholar.google.com"),
            "youtube": ("YouTube", "https://youtube.com"),
        }
        for kw, (name, url) in web_map.items():
            if lower == kw or lower == f"open {kw}":
                task.target = name
                task.entities.append(CanonicalEntity(name=name, entity_type="website", resolved_value=url))
                if task.resolution_source not in (ResolutionSource.USER_MODEL.value, ResolutionSource.EXPERIENCE.value, ResolutionSource.CONTEXTUAL.value):
                    task.resolution_source = ResolutionSource.NORMALIZED.value
                return task

        # Filesystem file entities (e.g. ".docx", ".csv", ".log", ".txt", ".py")
        if any(lower.endswith(ext) for ext in [".txt", ".py", ".md", ".json", ".csv", ".pdf", ".docx", ".doc", ".log", ".png", ".jpg"]):
            if not any(e.entity_type == "file" for e in task.entities):
                task.entities.append(CanonicalEntity(
                    name=target,
                    entity_type="file",
                    resolved_value=target,
                ))
            if task.resolution_source not in (ResolutionSource.USER_MODEL.value, ResolutionSource.EXPERIENCE.value, ResolutionSource.CONTEXTUAL.value):
                task.resolution_source = ResolutionSource.NORMALIZED.value
            return task

        # Browser keyword should not resolve to desktop app
        if lower in ("browser", "peramban"):
            return task

        # Application resolution via ApplicationResolver
        if task.intent == CanonicalIntent.OPEN and app_resolver:
            # Avoid resolving generic commands or file paths as desktop apps
            if not any(lower.startswith(p) for p in ["test", "pytest", "command", "file", "folder", "python", "node", "git", "http://", "https://"]):
                res = app_resolver.resolve(target, user_preferences=user_prefs)
                if res.status == "AMBIGUOUS":
                    task.ambiguity = True
                    task.ambiguity_candidates = [c.name for c in res.candidates]
                    task.confidence = res.confidence
                elif res.status == "RESOLVED" and res.application:
                    task.target = res.application.name
                    task.resolution_source = ResolutionSource.APPLICATION_DISCOVERY.value
                    task.confidence = res.confidence
                    task.entities.append(CanonicalEntity(
                        name=res.application.name,
                        entity_type="application",
                        resolved_value=res.application.executable_path,
                    ))

        return task

    @staticmethod
    def _get_confirmed_user_preferences(user_model: UserModelService) -> Dict[str, Any]:
        """Extracts confirmed user preferences dictionary from UserModelService."""
        prefs: Dict[str, Any] = {}
        for item in user_model.list_items(status=KnowledgeStatus.CONFIRMED, category=KnowledgeCategory.PREFERENCE):
            prefs[item.key] = item.value
        return prefs

    def record_user_vocabulary_candidate(
        self,
        phrase: str,
        meaning: Any,
        user_model: UserModelService,
        confidence: float = 0.7,
        source: str = "language_observation",
    ) -> KnowledgeItem:
        """
        Learns user-specific vocabulary by recording an INFERRED or CANDIDATE item in the User Model.
        Does NOT immediately treat it as CONFIRMED.
        """
        clean_phrase = phrase.strip().lower()
        item = KnowledgeItem(
            key=f"phrase:{clean_phrase}",
            value=meaning,
            category=KnowledgeCategory.PREFERENCE,
            scope=KnowledgeScope.USER,
            status=KnowledgeStatus.CANDIDATE,
            confidence=confidence,
            source=source,
            evidence=[f"Observed user natural language phrase: '{phrase}' referring to '{meaning}'"],
        )
        user_model.store.save(item)
        logger.info("Recorded candidate user vocabulary: '%s' -> '%s' (status=CANDIDATE)", phrase, meaning)
        return item
