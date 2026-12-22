"""
Filesystem root discovery and authorization manager for PCA.
Discovers user desktop and document folders (including OneDrive variants) while strictly protecting Windows system and credential directories.
"""

import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union

logger = logging.getLogger("PCA.FilesystemRoots")

STORE_PATH = Path("data") / "authorized_roots.json"

FORBIDDEN_PREFIXES = [
    Path(os.environ.get("WINDIR", r"C:\Windows")),
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
]


def is_forbidden_system_path(target_path: Union[str, Path]) -> Tuple[bool, str]:
    """
    Validates whether a path points inside protected Windows system directories
    or private credential folders (.ssh, .aws, .azure, AppData).
    """
    resolved = Path(target_path).resolve()
    resolved_str = str(resolved).lower()

    # 1. Windows system and program directories
    for forbidden in FORBIDDEN_PREFIXES:
        try:
            if resolved.is_relative_to(forbidden.resolve()):
                return True, f"Access denied to system directory: {forbidden}"
        except Exception:
            pass

    home = Path.home().resolve()

    # 2. Explicitly permit Temp directories for sandboxes, pytest fixtures, and temporary scratch
    temp_candidates = [
        Path(os.environ.get("TEMP", "")).resolve() if os.environ.get("TEMP") else None,
        Path(os.environ.get("TMP", "")).resolve() if os.environ.get("TMP") else None,
        (home / "AppData" / "Local" / "Temp").resolve(),
    ]
    for temp_dir in temp_candidates:
        if temp_dir:
            try:
                if resolved.is_relative_to(temp_dir):
                    return False, "Safe"
            except Exception:
                pass

    # 3. Credential and sensitive user directories
    sensitive_rel_dirs = [".ssh", ".aws", ".azure", ".gnupg", "appdata"]
    for s_dir in sensitive_rel_dirs:
        try:
            sensitive_path = (home / s_dir).resolve()
            if resolved.is_relative_to(sensitive_path):
                return True, f"Access denied to sensitive user directory: {s_dir}"
        except Exception:
            pass

    return False, "Safe"


def discover_default_user_roots() -> List[Path]:
    """
    Discovers standard accessible user directories on Windows.
    Includes Desktop, Documents, Downloads, and OneDrive mirrors if present.
    """
    home = Path.home().resolve()
    discovered: List[Path] = []

    standard_candidates = [
        home / "Desktop",
        home / "Documents",
        home / "Downloads",
        home / "Pictures",
        Path.cwd() / "workspace" / "sandbox",
    ]

    # Check OneDrive folder if active
    onedrive_var = os.environ.get("OneDrive") or os.environ.get("OneDriveConsumer")
    if onedrive_var:
        od_path = Path(onedrive_var).resolve()
        standard_candidates.extend([
            od_path / "Desktop",
            od_path / "Documents",
        ])

    for p in standard_candidates:
        if p.exists() and p.is_dir():
            is_forbidden, _ = is_forbidden_system_path(p)
            if not is_forbidden:
                discovered.append(p)

    return discovered


class AuthorizedRootsManager:
    """
    Manages persistent storage and runtime validation of user-authorized filesystem roots.
    """

    def __init__(self, store_file: Optional[Path] = None) -> None:
        self.store_file = store_file or STORE_PATH

    def load_roots(self) -> List[Path]:
        """Loads default discovered roots combined with user-granted custom roots."""
        roots = discover_default_user_roots()
        granted = self._read_stored_grants()
        for g in granted:
            if g not in roots and g.exists() and g.is_dir():
                is_forb, _ = is_forbidden_system_path(g)
                if not is_forb:
                    roots.append(g)
        return roots

    def grant_root(self, path: Union[str, Path]) -> Tuple[bool, str]:
        """
        Grants access to a new user-selected folder after verifying it is not a forbidden directory.
        """
        p = Path(path).resolve()
        if not p.exists() or not p.is_dir():
            return False, f"Folder does not exist: {p}"

        is_forb, reason = is_forbidden_system_path(p)
        if is_forb:
            logger.warning("Rejected root grant attempt for %s: %s", p, reason)
            return False, reason

        current_grants = self._read_stored_grants()
        if p not in current_grants:
            current_grants.append(p)
            self._write_stored_grants(current_grants)
            logger.info("User granted access to filesystem root: %s", p)

        return True, f"Successfully authorized root: {p}"

    def list_roots_metadata(self) -> List[Dict[str, Any]]:
        """Returns structured metadata for UI display."""
        roots = self.load_roots()
        stored = self._read_stored_grants()
        result = []
        for r in roots:
            result.append({
                "path": str(r),
                "name": r.name or str(r),
                "is_granted_custom": r in stored,
                "exists": r.exists(),
            })
        return result

    def _read_stored_grants(self) -> List[Path]:
        if not self.store_file.exists():
            return []
        try:
            with open(self.store_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return [Path(p).resolve() for p in data.get("roots", [])]
        except Exception as exc:
            logger.warning("Failed to read authorized roots store: %s", exc)
            return []

    def _write_stored_grants(self, roots: List[Path]) -> None:
        self.store_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(self.store_file, "w", encoding="utf-8") as f:
                json.dump({"roots": [str(r) for r in roots]}, f, indent=2)
        except Exception as exc:
            logger.error("Failed to write authorized roots store: %s", exc)
