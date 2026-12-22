"""
ApplicationResolver: Windows desktop application discovery and resolution.

Discovers installed Windows desktop applications via:
1. Start Menu shortcuts (.lnk)
2. Registry App Paths (HKLM / HKCU)
3. Known system tools and PATH lookups

Provides normalized resolution with alias generation, scoring, ambiguity
detection, and user-model preference integration.
"""

import logging
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from pydantic import BaseModel, Field

logger = logging.getLogger("PCA.ApplicationResolver")


class DiscoveredApplication(BaseModel):
    """Metadata representing an installed executable desktop application."""
    name: str
    executable_path: str
    aliases: List[str] = Field(default_factory=list)
    source: str = "unknown"
    description: Optional[str] = None
    publisher: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "executable_path": self.executable_path,
            "aliases": self.aliases,
            "source": self.source,
            "description": self.description,
            "publisher": self.publisher,
        }


class ResolutionResult(BaseModel):
    """Result of attempting to resolve an application query."""
    status: str  # "RESOLVED", "AMBIGUOUS", "NOT_FOUND"
    application: Optional[DiscoveredApplication] = None
    candidates: List[DiscoveredApplication] = Field(default_factory=list)
    confidence: float = 0.0
    reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "application": self.application.to_dict() if self.application else None,
            "candidates": [c.to_dict() for c in self.candidates],
            "confidence": self.confidence,
            "reason": self.reason,
        }


class WindowsApplicationDiscovery:
    """Discovers installed Windows executables using native OS facilities."""

    def __init__(self) -> None:
        self._is_windows = sys.platform == "win32"

    def is_supported_platform(self) -> bool:
        return self._is_windows

    def discover_all(self) -> List[DiscoveredApplication]:
        """Discovers all available applications from supported sources."""
        if not self._is_windows:
            logger.warning("WindowsApplicationDiscovery called on non-Windows platform: %s", sys.platform)
            return []

        discovered: Dict[str, DiscoveredApplication] = {}

        # 1. Start Menu shortcuts
        for app in self._discover_start_menu():
            norm_path = os.path.normpath(app.executable_path).lower()
            if norm_path not in discovered:
                discovered[norm_path] = app

        # 2. Registry App Paths
        for app in self._discover_registry_app_paths():
            norm_path = os.path.normpath(app.executable_path).lower()
            if norm_path not in discovered:
                discovered[norm_path] = app

        # 3. Known system executables
        for app in self._discover_known_system_apps():
            norm_path = os.path.normpath(app.executable_path).lower()
            if norm_path not in discovered:
                discovered[norm_path] = app

        apps = list(discovered.values())
        logger.info("Discovered %d unique desktop applications on Windows", len(apps))
        return apps

    def _discover_start_menu(self) -> List[DiscoveredApplication]:
        results: List[DiscoveredApplication] = []
        pdata = os.environ.get("ProgramData", r"C:\ProgramData")
        sm_all = Path(pdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        appdata = os.environ.get("APPDATA", "")
        sm_user = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" if appdata else None

        shell = None
        try:
            import win32com.client  # type: ignore
            shell = win32com.client.Dispatch("WScript.Shell")
        except Exception as e:
            logger.debug("Could not initialize WScript.Shell: %s", e)

        for folder in [sm_all, sm_user]:
            if not folder or not folder.exists():
                continue
            try:
                for lnk in folder.rglob("*.lnk"):
                    exe_path = ""
                    if shell is not None:
                        try:
                            sc = shell.CreateShortcut(str(lnk))
                            exe_path = sc.TargetPath or ""
                        except Exception:
                            pass

                    # Filter out non-executables and uninstallers
                    if exe_path and exe_path.lower().endswith((".exe", ".cmd", ".bat")):
                        if "uninstall" in exe_path.lower() or "unins000" in exe_path.lower():
                            continue
                        if os.path.isfile(exe_path):
                            app_name = lnk.stem
                            if "uninstall" in app_name.lower():
                                continue
                            results.append(
                                DiscoveredApplication(
                                    name=app_name,
                                    executable_path=exe_path,
                                    aliases=self._generate_aliases(app_name, exe_path),
                                    source="start_menu",
                                )
                            )
            except Exception as e:
                logger.debug("Error scanning Start Menu folder %s: %s", folder, e)

        return results

    def _discover_registry_app_paths(self) -> List[DiscoveredApplication]:
        results: List[DiscoveredApplication] = []
        try:
            import winreg  # type: ignore
            hives = [
                ("HKLM", winreg.HKEY_LOCAL_MACHINE),
                ("HKCU", winreg.HKEY_CURRENT_USER),
            ]
            for _, hive in hives:
                try:
                    key = winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\App Paths")
                    num_subkeys = winreg.QueryInfoKey(key)[0]
                    for i in range(num_subkeys):
                        sub_name = winreg.EnumKey(key, i)
                        try:
                            sub_key = winreg.OpenKey(key, sub_name)
                            val, _ = winreg.QueryValueEx(sub_key, "")
                            if val:
                                cleaned_val = val.strip('"\'' )
                                if cleaned_val.lower().endswith((".exe", ".cmd", ".bat")) and os.path.isfile(cleaned_val):
                                    if "uninstall" in cleaned_val.lower() or "uninstall" in sub_name.lower():
                                        continue
                                    app_name = sub_name.replace(".exe", "").replace(".EXE", "")
                                    results.append(
                                        DiscoveredApplication(
                                            name=app_name,
                                            executable_path=cleaned_val,
                                            aliases=self._generate_aliases(app_name, cleaned_val),
                                            source="registry",
                                        )
                                    )
                        except Exception:
                            pass
                except Exception:
                    pass
        except ImportError:
            pass

        return results

    def _discover_known_system_apps(self) -> List[DiscoveredApplication]:
        results: List[DiscoveredApplication] = []
        system_root = os.environ.get("SystemRoot", r"C:\Windows")
        candidates = [
            ("Notepad", os.path.join(system_root, "System32", "notepad.exe")),
            ("Calculator", os.path.join(system_root, "System32", "calc.exe")),
            ("Paint", os.path.join(system_root, "System32", "mspaint.exe")),
            ("Windows Explorer", os.path.join(system_root, "explorer.exe")),
            ("Settings", os.path.join(system_root, "ImmersiveControlPanel", "SystemSettings.exe")),
            ("Microsoft Edge", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
            ("Google Chrome", r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        ]

        for name, path in candidates:
            if os.path.isfile(path):
                results.append(
                    DiscoveredApplication(
                        name=name,
                        executable_path=path,
                        aliases=self._generate_aliases(name, path),
                        source="known_path",
                    )
                )

        return results

    @staticmethod
    def _generate_aliases(name: str, exe_path: str) -> List[str]:
        aliases: Set[str] = set()
        clean_name = name.strip()
        lower_name = clean_name.lower()
        aliases.add(lower_name)

        # Name without spaces
        no_spaces = re.sub(r"\s+", "", lower_name)
        if no_spaces:
            aliases.add(no_spaces)

        # Exe stem
        stem = Path(exe_path).stem.lower()
        aliases.add(stem)

        # Acronym if multiple words
        words = re.findall(r"[a-zA-Z0-9]+", lower_name)
        if len(words) > 1:
            acronym = "".join(w[0] for w in words)
            if len(acronym) >= 2:
                aliases.add(acronym)

        # Domain-specific common aliases
        if "visual studio code" in lower_name or stem == "code":
            aliases.update(["code", "vscode", "vsc", "visual studio code", "editor", "text editor"])
        elif "notepad" in lower_name or stem == "notepad":
            aliases.update(["notepad", "editor", "text editor", "txt"])
        elif "calc" in lower_name or stem == "calc" or "kalkulator" in lower_name:
            aliases.update(["calc", "calculator", "kalkulator"])
        elif "edge" in lower_name or stem == "msedge":
            aliases.update(["edge", "msedge", "microsoft edge", "browser", "web browser"])
        elif "chrome" in lower_name or stem == "chrome":
            aliases.update(["chrome", "google chrome", "browser", "web browser"])
        elif "explorer" in lower_name or stem == "explorer":
            aliases.update(["explorer", "files", "file explorer", "folder", "folders", "berkas", "direktori", "directory", "windows explorer"])
        elif "paint" in lower_name or stem == "mspaint":
            aliases.update(["paint", "mspaint"])
        elif "settings" in lower_name or "systemsettings" in stem or "setting" in lower_name:
            aliases.update(["settings", "pengaturan", "setelan", "system settings", "windows settings", "setting"])
        elif "hoyoplay" in lower_name or "hoyoplay" in exe_path.lower() or "hoyolab" in lower_name:
            aliases.update(["hoyoplay", "hoyolab", "hoyo", "mihoyo", "hoyoverse", "hoyo lab", "genshin launcher", "star rail launcher"])

        return sorted(list(aliases))


class ApplicationResolver:
    """
    Resolves application names or descriptions to DiscoveredApplication instances.
    """

    def __init__(
        self,
        discovery: Optional[WindowsApplicationDiscovery] = None,
        preloaded_apps: Optional[List[DiscoveredApplication]] = None,
    ) -> None:
        self.discovery = discovery or WindowsApplicationDiscovery()
        self._apps: List[DiscoveredApplication] = []
        if preloaded_apps is not None:
            self._apps = list(preloaded_apps)
        else:
            self.refresh()

    def refresh(self) -> None:
        """Refreshes the catalog of discovered applications from the OS."""
        self._apps = self.discovery.discover_all()

    def list_applications(self) -> List[DiscoveredApplication]:
        """Returns all currently registered applications."""
        return list(self._apps)

    def search(self, query: str) -> List[DiscoveredApplication]:
        """Finds applications matching query by name or alias."""
        q = query.strip().lower()
        if not q:
            return []
        matches: List[DiscoveredApplication] = []
        for app in self._apps:
            if q in app.name.lower() or any(q in alias for alias in app.aliases):
                matches.append(app)
        return matches

    def resolve(
        self,
        target: str,
        user_preferences: Optional[Dict[str, Any]] = None,
    ) -> ResolutionResult:
        """
        Resolves a user-provided target string into an application.

        Handles:
        - Exact name / alias / stem matching
        - Substring matching
        - User Model preference boosting
        - Ambiguity detection when multiple candidates tie
        """
        clean_target = self._normalize_target(target)
        if not clean_target:
            return ResolutionResult(
                status="NOT_FOUND",
                confidence=0.0,
                reason="Target application name is empty.",
            )

        user_prefs = user_preferences or {}

        # 1. First, check if user preferences directly identify the preferred application
        preferred_name = ""
        for key in ["preferred_text_editor", "text_editor", "editor", "browser", "preferred_browser"]:
            if key in user_prefs:
                val = str(user_prefs[key]).strip().lower()
                if clean_target in ("editor", "text editor", "code editor") and "editor" in key:
                    preferred_name = val
                    break
                elif clean_target in ("browser", "web browser") and "browser" in key:
                    preferred_name = val
                    break

        scored: List[Tuple[float, DiscoveredApplication]] = []
        for app in self._apps:
            score = self._score_match(clean_target, app)
            # Boost score if app matches user's preferred application
            if preferred_name and (
                preferred_name in app.name.lower()
                or preferred_name in [a.lower() for a in app.aliases]
            ):
                score += 0.5
            if score >= 0.5:
                scored.append((score, app))

        scored.sort(key=lambda x: x[0], reverse=True)

        if not scored:
            return ResolutionResult(
                status="NOT_FOUND",
                confidence=0.0,
                reason=f"Application '{target}' not found (no matching installed executable).",
            )

        top_score, top_app = scored[0]

        # Prioritize exact binary executable stem matches (e.g. cmd -> cmd.exe)
        exact_stem_matches = [app for s, app in scored if Path(app.executable_path).stem.lower() == clean_target]
        if exact_stem_matches:
            top_app = exact_stem_matches[0]
            return ResolutionResult(
                status="RESOLVED",
                application=top_app,
                candidates=[top_app],
                confidence=1.0,
                reason=f"Resolved '{target}' to exact executable stem match: {top_app.name} ({top_app.executable_path}).",
            )

        # 2. Check for ambiguity
        # Ambiguity occurs if multiple candidates have close scores (within 0.15) and both >= 0.7
        ambiguous_candidates = [
            app for s, app in scored if s >= 0.7 and (top_score - s) <= 0.15
        ]

        # If candidates all share the same executable stem (e.g. WindowsApps notepad vs System32 notepad),
        # they represent the same underlying program, not distinct application choices.
        distinct_stems = {Path(c.executable_path).stem.lower() for c in ambiguous_candidates}
        if len(ambiguous_candidates) > 1 and len(distinct_stems) > 1:
            return ResolutionResult(
                status="AMBIGUOUS",
                candidates=ambiguous_candidates,
                confidence=top_score,
                reason=(
                    f"Target '{target}' matches multiple installed applications: "
                    + ", ".join(c.name for c in ambiguous_candidates)
                ),
            )

        return ResolutionResult(
            status="RESOLVED",
            application=top_app,
            candidates=[top_app],
            confidence=min(1.0, top_score),
            reason=f"Resolved '{target}' to {top_app.name} ({top_app.executable_path}).",
        )

    @staticmethod
    def _normalize_target(target: str) -> str:
        s = target.strip().lower()
        # Remove common command prefixes like "open", "launch", "run", "start", "buka", "jalankan"
        s = re.sub(r"^(?:open|launch|run|start|buka|jalankan|tolong\s+buka|tolong\s+open)\s+", "", s)
        # Remove common nouns like "aplikasi", "app"
        s = re.sub(r"^(?:aplikasi|app)\s+", "", s)
        # Remove trailing .exe if present
        s = re.sub(r"\.exe$", "", s)
        return s.strip()

    @staticmethod
    def _score_match(target: str, app: DiscoveredApplication) -> float:
        app_name_lower = app.name.lower()
        aliases_lower = [a.lower() for a in app.aliases]
        stem = Path(app.executable_path).stem.lower()

        # Exact alias or exact stem match
        if target in aliases_lower or target == stem:
            return 1.0

        # Exact app name match
        if target == app_name_lower:
            return 1.0

        # Alias prefix or exact word match
        for alias in aliases_lower:
            if target == alias:
                return 1.0
            if f" {target} " in f" {alias} ":
                return 0.9

        # Target contained in app name
        if target in app_name_lower:
            return 0.8

        # App name contained in target
        if app_name_lower in target:
            return 0.75

        # Substring in aliases
        for alias in aliases_lower:
            if target in alias or alias in target:
                return 0.7

        return 0.0
