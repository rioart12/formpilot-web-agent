"""
FilesystemCapability: Real, sandboxed, deterministic filesystem interaction.

Supports:
- READ (text files only with size limits)
- LIST (directory contents with metadata)
- SEARCH (recursive filename pattern search)
- STAT (file/directory metadata)
- CREATE_DIR (directory creation)
- COPY (files and directories)
- MOVE (files and directories)
- RENAME (files and directories)
- DELETE (explicit confirmation required)

Security Invariants:
1. Strict sandbox: all operations must be confined to allowed_roots.
2. Canonical resolution: prevents path traversal, symlink escapes, and UNC paths.
3. Observe -> Act -> Observe -> Verify for all mutations.
4. Delete operations are irreversible and require confirmed=True.
5. No shell or arbitrary command execution.
"""

import fnmatch
import logging
import os
import re
import shutil
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from agent.brain.event_bus import EventBus
from agent.brain.models import AgentTask, BrainEvent, BrainEventType, CapabilityStatus
from agent.capabilities.base import BaseCapability
from agent.capabilities.filesystem_roots import (
    AuthorizedRootsManager,
    discover_default_user_roots,
    is_forbidden_system_path,
)

logger = logging.getLogger("PCA.FilesystemCapability")

# Default safe extensions for READ
SUPPORTED_TEXT_EXTENSIONS = {
    ".txt", ".md", ".json", ".csv", ".yaml", ".yml",
    ".xml", ".rsc", ".cfg", ".py", ".html", ".css", ".js",
}

# Maximum bytes allowed for a single file read (5 MB)
DEFAULT_MAX_READ_BYTES = 5 * 1024 * 1024

# Maximum results returned by list and search
DEFAULT_MAX_RESULTS = 500


class RiskLevel(str, Enum):
    """Explicit risk classification for filesystem operations."""
    LOW = "LOW"                      # READ, LIST, SEARCH, STAT
    MEDIUM = "MEDIUM"                # CREATE_DIR, COPY
    HIGH = "HIGH"                    # MOVE, RENAME
    IRREVERSIBLE = "IRREVERSIBLE"    # DELETE


class FilesystemErrorCode(str, Enum):
    """Deterministic, structured error codes for filesystem operations."""
    PATH_OUTSIDE_SANDBOX = "PATH_OUTSIDE_SANDBOX"
    PATH_NOT_FOUND = "PATH_NOT_FOUND"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    INVALID_PATH = "INVALID_PATH"
    UNSUPPORTED_FILE_TYPE = "UNSUPPORTED_FILE_TYPE"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
    ALREADY_EXISTS = "ALREADY_EXISTS"
    NOT_VERIFIED = "NOT_VERIFIED"
    OPERATION_FAILED = "OPERATION_FAILED"
    CONFIGURATION_ERROR = "CONFIGURATION_ERROR"


class FilesystemSecurityError(Exception):
    """Raised when an operation attempts to breach the sandbox."""
    def __init__(self, code: FilesystemErrorCode, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


_FILESYSTEM_KEYWORDS = [
    "file", "folder", "directory", "dir", "path", "mkdir", "create folder",
    "buat folder", "baca file", "read file", "list", "ls", "search file",
    "find file", "move", "pindah", "copy", "salin", "rename", "ganti nama",
    "delete", "hapus file", "rm", ".pdf", ".txt", ".md", ".json",
]


class FilesystemCapability(BaseCapability):
    """
    Real, sandboxed filesystem capability for PersonalBrain.
    """

    def __init__(
        self,
        allowed_roots: Optional[List[Union[str, Path]]] = None,
        max_read_bytes: int = DEFAULT_MAX_READ_BYTES,
        max_results: int = DEFAULT_MAX_RESULTS,
        roots_manager: Optional[AuthorizedRootsManager] = None,
    ) -> None:
        self.max_read_bytes = max_read_bytes
        self.max_results = max_results
        self.roots_manager = roots_manager or AuthorizedRootsManager()

        # Determine configured roots
        if allowed_roots is not None:
            self.allowed_roots: List[Path] = [Path(r).resolve() for r in allowed_roots]
            self._status = CapabilityStatus.AVAILABLE if self.allowed_roots else CapabilityStatus.NOT_IMPLEMENTED
        else:
            env_root = os.environ.get("PCA_FILESYSTEM_ROOT")
            if env_root:
                loaded = self.roots_manager.load_roots()
                env_path = Path(env_root).resolve()
                if env_path in loaded:
                    loaded.remove(env_path)
                loaded.insert(0, env_path)
                self.allowed_roots = loaded
                self._status = CapabilityStatus.AVAILABLE
            else:
                self.allowed_roots = []
                self._status = CapabilityStatus.NOT_IMPLEMENTED

    @property
    def name(self) -> str:
        return "filesystem"

    @property
    def description(self) -> str:
        if self._status == CapabilityStatus.AVAILABLE:
            roots_str = ", ".join(str(r) for r in self.allowed_roots)
            return f"Sandboxed filesystem operations inside: {roots_str}"
        return (
            "Safe filesystem operations: list directories, read text files, "
            "move and copy files. Destructive operations require confirmation. "
            "[NOT CONFIGURED - requires allowed workspace root]"
        )

    @property
    def status(self) -> CapabilityStatus:
        return self._status

    def matches(self, user_input: str) -> bool:
        lower = user_input.lower()
        if any(cmd in lower for cmd in [
            "run test", "run the test", "pytest", "python -m pytest",
            "git status", "check project status", "check the project status",
            "delete the project directory", "delete project directory", "delete project",
        ]):
            return False
        # Do not hijack opening Windows Explorer for plain folder/directory/berkas
        if re.search(r"^(?:please\s+|tolong\s+)?(?:open|launch|start|buka|jalankan)\s+(?:folder|direktori|directory|berkas|file\s+explorer|explorer)\s*$", lower.strip()):
            return False
        # Specific folder or file open commands with target belong to filesystem
        if re.search(r"\b(?:buka|open)\s+(?:file|dokumen|folder|direktori)\s+[a-zA-Z0-9_\-\.\/\\]+", lower):
            return True
        if re.search(r"\b(?:bkin|bikin|buat|create)\s+(?:folder|direktori|file|berkas)\b", lower):
            return True
        return any(kw in lower for kw in _FILESYSTEM_KEYWORDS)

    # -----------------------------------------------------------------------
    # Sandbox & Security Validation
    # -----------------------------------------------------------------------

    def _validate_path(
        self,
        target_path: Union[str, Path],
        must_exist: bool = False,
    ) -> Path:
        """
        Validates that a path is strictly inside one of the allowed_roots.
        Resolves symlinks and path traversal sequences.
        """
        if not self.allowed_roots:
            raise FilesystemSecurityError(
                FilesystemErrorCode.CONFIGURATION_ERROR,
                "No safe root configured for filesystem capability.",
            )

        path_str = str(target_path).strip()
        if not path_str:
            raise FilesystemSecurityError(
                FilesystemErrorCode.INVALID_PATH,
                "Target path cannot be empty.",
            )

        # Reject UNC / network paths
        if path_str.startswith(("//", "\\\\")):
            raise FilesystemSecurityError(
                FilesystemErrorCode.PATH_OUTSIDE_SANDBOX,
                f"UNC/network paths are not permitted: {path_str}",
            )

        p = Path(path_str)

        # If relative, anchor to the primary allowed root or find in any authorized root
        if not p.is_absolute():
            candidate = (self.allowed_roots[0] / p).resolve()
            if must_exist and not candidate.exists():
                for root in self.allowed_roots[1:]:
                    cand = (root / p).resolve()
                    if cand.exists():
                        candidate = cand
                        break
                if not candidate.exists():
                    # Case-insensitive match across authorized roots
                    for root in self.allowed_roots:
                        try:
                            for item in root.iterdir():
                                if item.name.lower() == p.name.lower():
                                    candidate = item.resolve()
                                    break
                            if candidate.exists():
                                break
                        except Exception:
                            pass
        else:
            candidate = p.resolve()

        # Strict containment check
        contained = False
        for root in self.allowed_roots:
            try:
                candidate.relative_to(root)
                contained = True
                break
            except ValueError:
                continue

        if not contained:
            raise FilesystemSecurityError(
                FilesystemErrorCode.PATH_OUTSIDE_SANDBOX,
                f"Path '{target_path}' resolves outside allowed sandbox: {candidate}",
            )

        # Defense-in-depth: check against Windows system and credential directories
        is_forb, forb_reason = is_forbidden_system_path(candidate)
        if is_forb:
            raise FilesystemSecurityError(
                FilesystemErrorCode.PATH_OUTSIDE_SANDBOX,
                forb_reason,
            )

        # Check symlink target if path exists
        if candidate.is_symlink():
            real_target = candidate.resolve()
            target_contained = any(real_target.is_relative_to(root) for root in self.allowed_roots)
            if not target_contained:
                raise FilesystemSecurityError(
                    FilesystemErrorCode.PATH_OUTSIDE_SANDBOX,
                    f"Symlink target points outside sandbox: {real_target}",
                )

        if must_exist and not candidate.exists():
            raise FileNotFoundError(f"Path does not exist: {target_path}")

        return candidate

    def grant_root(self, path: Union[str, Path]) -> Tuple[bool, str]:
        """Grants access to a user-specified folder after security validation."""
        success, msg = self.roots_manager.grant_root(path)
        if success:
            p = Path(path).resolve()
            if p not in self.allowed_roots:
                self.allowed_roots.append(p)
        return success, msg

    def open_file(self, path: Union[str, Path]) -> Dict[str, Any]:
        """Opens a file with the system default application on Windows."""
        try:
            target = self._validate_path(path, must_exist=True)
            if not target.is_file():
                return {
                    "operation": "open_file",
                    "risk": RiskLevel.LOW.value,
                    "status": FilesystemErrorCode.INVALID_PATH.value,
                    "error": f"Path is not a file: {path}",
                    "verified": False,
                }

            if hasattr(os, "startfile"):
                os.startfile(str(target))
            else:
                import subprocess
                subprocess.Popen(["start", "", str(target)], shell=True)

            return {
                "operation": "open_file",
                "risk": RiskLevel.LOW.value,
                "status": "COMPLETED",
                "path": str(target),
                "filename": target.name,
                "verified": True,
                "error": None,
            }
        except FilesystemSecurityError as sec_err:
            return {
                "operation": "open_file",
                "risk": RiskLevel.LOW.value,
                "status": sec_err.code.value,
                "error": sec_err.message,
                "verified": False,
            }
        except FileNotFoundError:
            return {
                "operation": "open_file",
                "risk": RiskLevel.LOW.value,
                "status": FilesystemErrorCode.PATH_NOT_FOUND.value,
                "error": f"File not found: {path}",
                "verified": False,
            }
        except Exception as exc:
            return {
                "operation": "open_file",
                "risk": RiskLevel.LOW.value,
                "status": FilesystemErrorCode.OPERATION_FAILED.value,
                "error": str(exc),
                "verified": False,
            }

    def open_folder(self, path: Union[str, Path]) -> Dict[str, Any]:
        """Opens a folder in Windows File Explorer."""
        try:
            target = self._validate_path(path, must_exist=True)
            if not target.is_dir():
                return {
                    "operation": "open_folder",
                    "risk": RiskLevel.LOW.value,
                    "status": FilesystemErrorCode.INVALID_PATH.value,
                    "error": f"Path is not a directory: {path}",
                    "verified": False,
                }

            if hasattr(os, "startfile"):
                os.startfile(str(target))
            else:
                import subprocess
                subprocess.Popen(["explorer.exe", str(target)])

            return {
                "operation": "open_folder",
                "risk": RiskLevel.LOW.value,
                "status": "COMPLETED",
                "path": str(target),
                "folder_name": target.name,
                "verified": True,
                "error": None,
            }
        except FilesystemSecurityError as sec_err:
            return {
                "operation": "open_folder",
                "risk": RiskLevel.LOW.value,
                "status": sec_err.code.value,
                "error": sec_err.message,
                "verified": False,
            }
        except FileNotFoundError:
            return {
                "operation": "open_folder",
                "risk": RiskLevel.LOW.value,
                "status": FilesystemErrorCode.PATH_NOT_FOUND.value,
                "error": f"Folder not found: {path}",
                "verified": False,
            }
        except Exception as exc:
            return {
                "operation": "open_folder",
                "risk": RiskLevel.LOW.value,
                "status": FilesystemErrorCode.OPERATION_FAILED.value,
                "error": str(exc),
                "verified": False,
            }

    # -----------------------------------------------------------------------
    # Core Filesystem Operations (Deterministic & Observable)
    # -----------------------------------------------------------------------

    def list_dir(self, path: Union[str, Path] = ".") -> Dict[str, Any]:
        """Lists directory entries with structured metadata."""
        try:
            target = self._validate_path(path, must_exist=True)
            if not target.is_dir():
                return {
                    "operation": "list",
                    "risk": RiskLevel.LOW.value,
                    "status": FilesystemErrorCode.INVALID_PATH.value,
                    "error": f"Path is not a directory: {path}",
                    "verified": False,
                }

            entries = []
            count = 0
            for item in target.iterdir():
                if count >= self.max_results:
                    break
                is_directory = item.is_dir()
                stat_info = item.stat()
                entries.append({
                    "name": item.name,
                    "path": str(item.relative_to(self.allowed_roots[0])),
                    "type": "directory" if is_directory else "file",
                    "size": 0 if is_directory else stat_info.st_size,
                    "modified_at": stat_info.st_mtime,
                })
                count += 1

            return {
                "operation": "list",
                "risk": RiskLevel.LOW.value,
                "status": "VERIFIED",
                "path": str(path),
                "entries": entries,
                "count": len(entries),
                "verified": True,
                "error": None,
            }
        except FilesystemSecurityError as sec_err:
            return {
                "operation": "list",
                "risk": RiskLevel.LOW.value,
                "status": sec_err.code.value,
                "error": sec_err.message,
                "verified": False,
            }
        except FileNotFoundError:
            return {
                "operation": "list",
                "risk": RiskLevel.LOW.value,
                "status": FilesystemErrorCode.PATH_NOT_FOUND.value,
                "error": f"Directory not found: {path}",
                "verified": False,
            }

    def read_file(self, path: Union[str, Path]) -> Dict[str, Any]:
        """Reads content of a supported text file within size limits."""
        try:
            target = self._validate_path(path, must_exist=True)
            if not target.is_file():
                return {
                    "operation": "read",
                    "risk": RiskLevel.LOW.value,
                    "status": FilesystemErrorCode.INVALID_PATH.value,
                    "error": f"Path is not a regular file: {path}",
                    "verified": False,
                }

            # File type check
            suffix = target.suffix.lower()
            if suffix not in SUPPORTED_TEXT_EXTENSIONS:
                return {
                    "operation": "read",
                    "risk": RiskLevel.LOW.value,
                    "status": FilesystemErrorCode.UNSUPPORTED_FILE_TYPE.value,
                    "error": f"Unsupported file extension '{suffix}'. Only text formats are readable.",
                    "verified": False,
                }

            # File size limit check
            size = target.stat().st_size
            if size > self.max_read_bytes:
                return {
                    "operation": "read",
                    "risk": RiskLevel.LOW.value,
                    "status": FilesystemErrorCode.FILE_TOO_LARGE.value,
                    "error": f"File size ({size} bytes) exceeds limit ({self.max_read_bytes} bytes).",
                    "verified": False,
                }

            with open(target, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()

            return {
                "operation": "read",
                "risk": RiskLevel.LOW.value,
                "status": "VERIFIED",
                "path": str(path),
                "content": content,
                "size": size,
                "verified": True,
                "error": None,
            }
        except FilesystemSecurityError as sec_err:
            return {
                "operation": "read",
                "risk": RiskLevel.LOW.value,
                "status": sec_err.code.value,
                "error": sec_err.message,
                "verified": False,
            }
        except FileNotFoundError:
            return {
                "operation": "read",
                "risk": RiskLevel.LOW.value,
                "status": FilesystemErrorCode.PATH_NOT_FOUND.value,
                "error": f"File not found: {path}",
                "verified": False,
            }

    def search(
        self,
        root_path: Union[str, Path] = ".",
        query: str = "*",
    ) -> Dict[str, Any]:
        """Recursively searches for matching filenames under root_path."""
        try:
            target = self._validate_path(root_path, must_exist=True)
            matches = []
            pattern = query.strip()
            # If no glob wildcards provided, treat as substring match
            is_glob = any(char in pattern for char in ["*", "?", "["])

            count = 0
            for root, dirs, files in os.walk(target):
                current_dir = Path(root)
                # Filter out symlink escapes during traversal
                try:
                    self._validate_path(current_dir)
                except FilesystemSecurityError:
                    dirs.clear()
                    continue

                for f in files:
                    if count >= self.max_results:
                        break
                    matched = fnmatch.fnmatch(f.lower(), pattern.lower()) if is_glob else (pattern.lower() in f.lower())
                    if matched:
                        file_path = current_dir / f
                        stat_info = file_path.stat()
                        matches.append({
                            "name": f,
                            "path": str(file_path.relative_to(self.allowed_roots[0])),
                            "size": stat_info.st_size,
                            "modified_at": stat_info.st_mtime,
                        })
                        count += 1
                if count >= self.max_results:
                    break

            return {
                "operation": "search",
                "risk": RiskLevel.LOW.value,
                "status": "VERIFIED",
                "query": query,
                "matches": matches,
                "found_files": [m["path"] for m in matches],
                "path": matches[0]["path"] if matches else None,
                "count": len(matches),
                "verified": True,
                "error": None,
            }
        except FilesystemSecurityError as sec_err:
            return {
                "operation": "search",
                "risk": RiskLevel.LOW.value,
                "status": sec_err.code.value,
                "error": sec_err.message,
                "verified": False,
            }
        except FileNotFoundError:
            return {
                "operation": "search",
                "risk": RiskLevel.LOW.value,
                "status": FilesystemErrorCode.PATH_NOT_FOUND.value,
                "error": f"Search root not found: {root_path}",
                "verified": False,
            }

    def stat(self, path: Union[str, Path]) -> Dict[str, Any]:
        """Retrieves file/directory metadata."""
        try:
            target = self._validate_path(path, must_exist=True)
            stat_info = target.stat()
            return {
                "operation": "stat",
                "risk": RiskLevel.LOW.value,
                "status": "VERIFIED",
                "path": str(path),
                "exists": True,
                "type": "directory" if target.is_dir() else "file",
                "size": stat_info.st_size,
                "modified_at": stat_info.st_mtime,
                "verified": True,
                "error": None,
            }
        except FilesystemSecurityError as sec_err:
            return {
                "operation": "stat",
                "risk": RiskLevel.LOW.value,
                "status": sec_err.code.value,
                "error": sec_err.message,
                "verified": False,
            }
        except FileNotFoundError:
            return {
                "operation": "stat",
                "risk": RiskLevel.LOW.value,
                "status": FilesystemErrorCode.PATH_NOT_FOUND.value,
                "exists": False,
                "error": f"Path not found: {path}",
                "verified": False,
            }

    def create_dir(self, path: Union[str, Path]) -> Dict[str, Any]:
        """
        Creates a new directory (Observe -> Act -> Observe -> Verify).
        """
        try:
            target = self._validate_path(path, must_exist=False)
            # Precondition observation
            if target.exists():
                return {
                    "operation": "create_dir",
                    "risk": RiskLevel.MEDIUM.value,
                    "status": FilesystemErrorCode.ALREADY_EXISTS.value,
                    "error": f"Directory already exists: {path}",
                    "verified": False,
                }

            # Act
            target.mkdir(parents=True, exist_ok=False)

            # Postcondition observation & Verification
            verified = target.is_dir()
            return {
                "operation": "create_dir",
                "risk": RiskLevel.MEDIUM.value,
                "status": "VERIFIED" if verified else FilesystemErrorCode.NOT_VERIFIED.value,
                "path": str(path),
                "verified": verified,
                "error": None if verified else "Directory creation could not be verified in postcondition observation.",
            }
        except FilesystemSecurityError as sec_err:
            return {
                "operation": "create_dir",
                "risk": RiskLevel.MEDIUM.value,
                "status": sec_err.code.value,
                "error": sec_err.message,
                "verified": False,
            }
        except Exception as e:
            return {
                "operation": "create_dir",
                "risk": RiskLevel.MEDIUM.value,
                "status": FilesystemErrorCode.OPERATION_FAILED.value,
                "error": str(e),
                "verified": False,
            }

    def write_file(
        self,
        path: Union[str, Path],
        content: str = "",
    ) -> Dict[str, Any]:
        """
        Creates or writes content to a file (Observe -> Act -> Observe -> Verify).
        """
        try:
            target = self._validate_path(path, must_exist=False)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content or "", encoding="utf-8")
            if target.is_file():
                return {
                    "operation": "write",
                    "risk": RiskLevel.LOW.value,
                    "status": "VERIFIED",
                    "path": str(target),
                    "size": len(content or ""),
                    "verified": True,
                    "error": None,
                }
            return {
                "operation": "write",
                "risk": RiskLevel.LOW.value,
                "status": FilesystemErrorCode.OPERATION_FAILED.value,
                "error": "File verification failed after write.",
                "verified": False,
            }
        except FilesystemSecurityError as sec_err:
            return {
                "operation": "write",
                "risk": RiskLevel.LOW.value,
                "status": sec_err.code.value,
                "error": sec_err.message,
                "verified": False,
            }
        except Exception as e:
            return {
                "operation": "write",
                "risk": RiskLevel.LOW.value,
                "status": FilesystemErrorCode.OPERATION_FAILED.value,
                "error": str(e),
                "verified": False,
            }

    def copy(
        self,
        src: Union[str, Path],
        dst: Union[str, Path],
    ) -> Dict[str, Any]:
        """
        Copies a file or directory (Observe -> Act -> Observe -> Verify).
        """
        try:
            source = self._validate_path(src, must_exist=True)
            destination = self._validate_path(dst, must_exist=False)

            # Precondition
            if not source.exists():
                return {
                    "operation": "copy",
                    "risk": RiskLevel.MEDIUM.value,
                    "status": FilesystemErrorCode.PATH_NOT_FOUND.value,
                    "error": f"Source path not found: {src}",
                    "verified": False,
                }

            # If destination is existing directory, copy inside it
            final_dst = destination / source.name if destination.is_dir() else destination

            # Act
            if source.is_dir():
                shutil.copytree(source, final_dst)
            else:
                shutil.copy2(source, final_dst)

            # Postcondition & Verification
            verified = final_dst.exists()
            if verified and source.is_file():
                verified = (final_dst.stat().st_size == source.stat().st_size)

            return {
                "operation": "copy",
                "risk": RiskLevel.MEDIUM.value,
                "status": "VERIFIED" if verified else FilesystemErrorCode.NOT_VERIFIED.value,
                "src": str(src),
                "dst": str(dst),
                "verified": verified,
                "error": None if verified else "Copy postcondition verification failed.",
            }
        except FilesystemSecurityError as sec_err:
            return {
                "operation": "copy",
                "risk": RiskLevel.MEDIUM.value,
                "status": sec_err.code.value,
                "error": sec_err.message,
                "verified": False,
            }
        except FileNotFoundError:
            return {
                "operation": "copy",
                "risk": RiskLevel.MEDIUM.value,
                "status": FilesystemErrorCode.PATH_NOT_FOUND.value,
                "error": f"Source path not found: {src}",
                "verified": False,
            }
        except Exception as e:
            return {
                "operation": "copy",
                "risk": RiskLevel.MEDIUM.value,
                "status": FilesystemErrorCode.OPERATION_FAILED.value,
                "error": str(e),
                "verified": False,
            }

    def move(
        self,
        src: Union[str, Path],
        dst: Union[str, Path],
        create_destination: bool = False,
    ) -> Dict[str, Any]:
        """
        Moves a file or directory (Observe -> Act -> Observe -> Verify).
        """
        try:
            source = self._validate_path(src, must_exist=True)
            destination = self._validate_path(dst, must_exist=False)

            # Precondition
            if not source.exists():
                return {
                    "operation": "move",
                    "risk": RiskLevel.HIGH.value,
                    "status": FilesystemErrorCode.PATH_NOT_FOUND.value,
                    "error": f"Source path not found: {src}",
                    "verified": False,
                }

            is_dir_target = destination.is_dir() or str(dst).endswith(("/", "\\")) or (destination.suffix == "" and source.is_file())
            if is_dir_target:
                if not destination.exists():
                    if create_destination:
                        destination.mkdir(parents=True, exist_ok=True)
                    else:
                        return {
                            "operation": "move",
                            "risk": RiskLevel.HIGH.value,
                            "status": FilesystemErrorCode.PATH_NOT_FOUND.value,
                            "error": f"Destination directory not found: {dst}",
                            "verified": False,
                        }
                final_dst = destination / source.name
            else:
                if not destination.parent.exists():
                    if create_destination:
                        destination.parent.mkdir(parents=True, exist_ok=True)
                    else:
                        return {
                            "operation": "move",
                            "risk": RiskLevel.HIGH.value,
                            "status": FilesystemErrorCode.PATH_NOT_FOUND.value,
                            "error": f"Destination directory not found: {destination.parent}",
                            "verified": False,
                            "success": False,
                        }
                final_dst = destination

            # Act
            shutil.move(str(source), str(final_dst))

            # Postcondition & Verification: source absent AND destination present
            verified = (not source.exists()) and final_dst.exists()

            return {
                "operation": "move",
                "risk": RiskLevel.HIGH.value,
                "status": "VERIFIED" if verified else FilesystemErrorCode.NOT_VERIFIED.value,
                "src": str(src),
                "dst": str(dst),
                "final_destination": str(final_dst),
                "path": str(final_dst),
                "verified": verified,
                "success": verified,
                "error": None if verified else "Move verification failed: source still exists or destination missing.",
            }
        except FilesystemSecurityError as sec_err:
            return {
                "operation": "move",
                "risk": RiskLevel.HIGH.value,
                "status": sec_err.code.value,
                "error": sec_err.message,
                "verified": False,
                "success": False,
            }
        except FileNotFoundError:
            src_missing = not Path(src).exists()
            err_msg = f"Source path not found: {src}" if src_missing else f"Destination directory not found: {dst}"
            return {
                "operation": "move",
                "risk": RiskLevel.HIGH.value,
                "status": FilesystemErrorCode.PATH_NOT_FOUND.value,
                "error": err_msg,
                "verified": False,
                "success": False,
            }
        except Exception as e:
            return {
                "operation": "move",
                "risk": RiskLevel.HIGH.value,
                "status": FilesystemErrorCode.OPERATION_FAILED.value,
                "error": str(e),
                "verified": False,
            }

    def rename(
        self,
        src: Union[str, Path],
        dst: Union[str, Path],
    ) -> Dict[str, Any]:
        """
        Renames a file or directory (Observe -> Act -> Observe -> Verify).
        """
        try:
            source = self._validate_path(src, must_exist=True)
            destination = self._validate_path(dst, must_exist=False)

            if destination.exists():
                return {
                    "operation": "rename",
                    "risk": RiskLevel.HIGH.value,
                    "status": FilesystemErrorCode.ALREADY_EXISTS.value,
                    "error": f"Destination path already exists: {dst}",
                    "verified": False,
                }

            # Act
            source.rename(destination)

            # Postcondition & Verification
            verified = (not source.exists()) and destination.exists()
            return {
                "operation": "rename",
                "risk": RiskLevel.HIGH.value,
                "status": "VERIFIED" if verified else FilesystemErrorCode.NOT_VERIFIED.value,
                "src": str(src),
                "dst": str(dst),
                "verified": verified,
                "error": None if verified else "Rename verification failed.",
            }
        except FilesystemSecurityError as sec_err:
            return {
                "operation": "rename",
                "risk": RiskLevel.HIGH.value,
                "status": sec_err.code.value,
                "error": sec_err.message,
                "verified": False,
            }
        except FileNotFoundError:
            return {
                "operation": "rename",
                "risk": RiskLevel.HIGH.value,
                "status": FilesystemErrorCode.PATH_NOT_FOUND.value,
                "error": f"Source path not found: {src}",
                "verified": False,
            }
        except Exception as e:
            return {
                "operation": "rename",
                "risk": RiskLevel.HIGH.value,
                "status": FilesystemErrorCode.OPERATION_FAILED.value,
                "error": str(e),
                "verified": False,
            }

    def delete(
        self,
        path: Union[str, Path],
        confirmed: bool = False,
    ) -> Dict[str, Any]:
        """
        Deletes a file or directory. Requires explicit confirmation (confirmed=True).
        """
        try:
            target = self._validate_path(path, must_exist=True)

            # Mandatory confirmation check
            if not confirmed:
                logger.warning("Blocked unconfirmed delete operation on: %s", path)
                return {
                    "operation": "delete",
                    "risk": RiskLevel.IRREVERSIBLE.value,
                    "status": FilesystemErrorCode.CONFIRMATION_REQUIRED.value,
                    "path": str(path),
                    "verified": False,
                    "error": "Explicit confirmation (confirmed=True) required for irreversible delete operation.",
                }

            # Act
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()

            # Postcondition & Verification
            verified = not target.exists()
            return {
                "operation": "delete",
                "risk": RiskLevel.IRREVERSIBLE.value,
                "status": "VERIFIED" if verified else FilesystemErrorCode.NOT_VERIFIED.value,
                "path": str(path),
                "verified": verified,
                "error": None if verified else "Delete verification failed: target still exists.",
            }
        except FilesystemSecurityError as sec_err:
            return {
                "operation": "delete",
                "risk": RiskLevel.IRREVERSIBLE.value,
                "status": sec_err.code.value,
                "error": sec_err.message,
                "verified": False,
            }
        except FileNotFoundError:
            return {
                "operation": "delete",
                "risk": RiskLevel.IRREVERSIBLE.value,
                "status": FilesystemErrorCode.PATH_NOT_FOUND.value,
                "error": f"Target path to delete not found: {path}",
                "verified": False,
            }
        except Exception as e:
            return {
                "operation": "delete",
                "risk": RiskLevel.IRREVERSIBLE.value,
                "status": FilesystemErrorCode.OPERATION_FAILED.value,
                "error": str(e),
                "verified": False,
            }

    # -----------------------------------------------------------------------
    # Execution Dispatcher for PersonalBrain
    # -----------------------------------------------------------------------

    async def execute(
        self,
        task: AgentTask,
        event_bus: EventBus,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """
        Executes a filesystem task submitted through PersonalBrain.
        """
        if self._status == CapabilityStatus.NOT_IMPLEMENTED:
            raise NotImplementedError(
                "FilesystemCapability is not configured with an allowed root (e.g. PCA_FILESYSTEM_ROOT). "
                "Configure a workspace root to enable filesystem operations."
            )

        await event_bus.emit(BrainEvent(
            task_id=task.task_id,
            type=BrainEventType.EXECUTION_STARTED,
            data={"capability": "filesystem"},
        ))

        # Determine operation and parameters from task context or heuristic extraction
        ctx = task.context or {}
        op = ctx.get("operation") or ctx.get("action")
        path = ctx.get("source") or ctx.get("src") or ctx.get("path") or ctx.get("target")
        dst = ctx.get("destination") or ctx.get("dst") or ctx.get("new_name") or (ctx.get("target") if ctx.get("target") != path else None)
        query = ctx.get("query")
        content = ctx.get("content", "")
        confirmed = ctx.get("confirmed", False)
        create_dest = (
            ctx.get("create_destination", False)
            or ctx.get("auto_create_dir", False)
            or ctx.get("permit_create_dir", False)
        )

        # Heuristic intent parser if context is not explicitly structured
        user_input_lower = task.user_input.lower()
        if not op:
            if any(k in user_input_lower for k in ["buat file", "create file", "touch"]):
                op = "write"
                match_cf = re.search(r"(?:buat\s+file|create\s+file|touch)\s+([^\s]+)", task.user_input, re.IGNORECASE)
                if match_cf:
                    path = match_cf.group(1)
            elif any(k in user_input_lower for k in ["find", "search", "cari", "*.pdf", "*.txt"]):
                op = "search"
                # extract query if possible
                match_pdf = re.search(r"(\*\.\w+|\b\w+\.pdf\b)", task.user_input)
                query = match_pdf.group(1) if match_pdf else "pdf"
                path = ctx.get("path", ".")
            elif any(k in user_input_lower for k in ["list", "ls", "dir"]):
                op = "list"
                path = ctx.get("path", ".")
            elif any(k in user_input_lower for k in ["mkdir", "create folder", "buat folder"]):
                op = "create_dir"
                match_folder = re.search(r"(?:folder|dir)\s+([A-Za-z0-9_\-/]+)", task.user_input, re.IGNORECASE)
                path = match_folder.group(1) if match_folder else "New_Folder"
            elif any(k in user_input_lower for k in ["rename", "ganti nama"]):
                op = "rename"
                match_ren = re.search(r"(?:rename|ganti\s+nama)\s+(?:file\s+)?([^\s]+)\s+(?:menjadi|jadi|to)\s+([^\s]+)", task.user_input, re.IGNORECASE)
                if match_ren:
                    path = match_ren.group(1)
                    dst = match_ren.group(2)
            elif any(k in user_input_lower for k in ["move", "pindah"]):
                op = "move"
                # Try to extract source and destination
                match_move = re.search(r"move\s+([^\s]+)\s+to\s+([^\s]+)", task.user_input, re.IGNORECASE)
                if match_move:
                    path = match_move.group(1)
                    dst = match_move.group(2)
            elif any(k in user_input_lower for k in ["delete", "hapus"]):
                op = "delete"
                match_del = re.search(r"(?:delete|hapus)\s+([^\s]+)", task.user_input, re.IGNORECASE)
                if match_del:
                    path = match_del.group(1)
            elif any(k in user_input_lower for k in ["buka file", "open file"]):
                op = "open_file"
                match_f = re.search(r"(?:buka|open)\s+(?:file\s+|dokumen\s+)?([^\s]+)", task.user_input, re.IGNORECASE)
                if match_f:
                    path = match_f.group(1)
            elif any(k in user_input_lower for k in ["buka folder", "open folder"]):
                op = "open_folder"
                match_fo = re.search(r"(?:buka|open)\s+(?:folder\s+|direktori\s+)?([^\s]+)", task.user_input, re.IGNORECASE)
                if match_fo:
                    path = match_fo.group(1)
            elif any(k in user_input_lower for k in ["read", "baca"]):
                op = "read"
                match_read = re.search(r"(?:read|baca)\s+(?:isi\s+)?(?:file\s+)?([^\s]+)", task.user_input, re.IGNORECASE)
                if match_read:
                    path = match_read.group(1)

        result: Dict[str, Any] = {}
        if op == "list":
            result = self.list_dir(path or ".")
        elif op == "read":
            result = self.read_file(path or ".")
        elif op == "search":
            result = self.search(path or ".", query or "*")
        elif op == "stat":
            result = self.stat(path or ".")
        elif op == "create_dir":
            result = self.create_dir(path or "New_Folder")
        elif op in ("write", "write_file", "create_file", "touch"):
            result = self.write_file(path or dst or ".", content or "")
        elif op == "copy":
            result = self.copy(path or ".", dst or ".")
        elif op == "move":
            result = self.move(path or ".", dst or ".", create_destination=create_dest)
        elif op == "rename":
            result = self.rename(path or ".", dst or ".")
        elif op == "delete":
            result = self.delete(path or ".", confirmed=confirmed)
        elif op in ("open_file", "buka_file"):
            result = self.open_file(path or ".")
        elif op in ("open_folder", "buka_folder"):
            result = self.open_folder(path or ".")
        elif op in ("open", "buka"):
            target_to_open = path or dst or "."
            try:
                candidate = self._validate_path(target_to_open)
                if candidate.is_dir():
                    result = self.open_folder(candidate)
                else:
                    result = self.open_file(candidate)
            except Exception:
                result = self.open_file(target_to_open)
        elif op == "grant_root":
            ok, msg = self.grant_root(path or ".")
            result = {
                "operation": "grant_root",
                "risk": RiskLevel.LOW.value,
                "status": "COMPLETED" if ok else FilesystemErrorCode.OPERATION_FAILED.value,
                "path": str(path),
                "error": msg if not ok else None,
                "verified": ok,
            }
        else:
            result = {
                "operation": "unknown",
                "risk": RiskLevel.LOW.value,
                "status": FilesystemErrorCode.INVALID_PATH.value,
                "error": f"Could not determine filesystem operation from input: '{task.user_input}'",
                "verified": False,
            }

        is_verified = result.get("verified", False)
        verification = {
            "verified": is_verified,
            "method": "filesystem_pre_post_observation",
            "evidence": {
                "operation": result.get("operation"),
                "status": result.get("status"),
                "error": result.get("error"),
            },
        }

        await event_bus.emit(BrainEvent(
            task_id=task.task_id,
            type=BrainEventType.EXECUTION_COMPLETED,
            data={
                "capability": "filesystem",
                "status": result.get("status"),
                "verified": is_verified,
            },
        ))

        return result, verification
