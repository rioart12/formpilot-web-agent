"""
TerminalCapability: Sandboxed, controlled command execution for PersonalBrain.

Supports:
- RUN_COMMAND (controlled execution with bounded timeout, output truncation, sanitized env)
- CHECK_COMMAND (policy, risk, and sandbox validation without execution)
- GET_WORKING_DIRECTORY (retrieval of allowed working directory boundaries)
- GET_ENVIRONMENT_INFO (sanitized environment and platform inspection)

Security Invariants:
1. Strict sandbox: all commands must execute with working directory within allowed_working_roots.
2. No arbitrary shell execution (shell=False exclusively).
3. No shell operators by default (&&, ||, ;, |, >, >>, <, $(, `, &).
4. No terminal command may bypass Filesystem sandbox boundaries.
5. No dangerous/elevated command without explicit confirmation (confirmed=True).
6. Every command has a bounded timeout (default 30s, max 120s).
7. Output size is strictly bounded with truncation flags (MAX_OUTPUT_BYTES = 500KB).
8. Secrets and credentials are not exposed through sanitized environment.
9. No unrestricted fallback working directory (requires explicit configuration).
10. Default-deny command policy.
"""

import logging
import os
import re
import shlex
import shutil
import subprocess
import sys
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from agent.brain.event_bus import EventBus
from agent.brain.models import AgentTask, BrainEvent, BrainEventType, CapabilityStatus
from agent.capabilities.base import BaseCapability

logger = logging.getLogger("PCA.TerminalCapability")

# Resource limits
DEFAULT_TIMEOUT_SECONDS = 30
MAX_TIMEOUT_SECONDS = 120
MAX_OUTPUT_BYTES = 500 * 1024  # 500 KB limit for stdout/stderr

# Forbidden shell operator tokens and characters
FORBIDDEN_SHELL_OPERATORS = [
    "&&", "||", ";", "|", ">", ">>", "<", "$(", "`", "&", "\n", "\r",
]

# Sensitive patterns filtered from child process environments
SECRET_ENV_PATTERNS = [
    "TOKEN", "SECRET", "PASSWORD", "API_KEY", "CREDENTIAL",
    "PRIVATE_KEY", "AUTH", "COOKIE", "BEARER", "ACCESS_KEY", "AWS_SECRET",
]

# Essential environment variables retained for execution runtime
ESSENTIAL_ENV_VARS = [
    "PATH", "SYSTEMROOT", "SYSTEMDRIVE", "TEMP", "TMP", "COMSPEC",
    "PATHEXT", "PYTHONPATH", "LANG", "LC_ALL", "USERPROFILE", "HOME", "WINDIR",
]


class TerminalRiskLevel(str, Enum):
    """Explicit risk classification for terminal command execution."""
    LOW = "LOW"                      # Read-only commands, git status, version checks
    MEDIUM = "MEDIUM"                # Tests, builds, package metadata inspection
    HIGH = "HIGH"                    # Package installs, git reset/checkout, process manipulation
    IRREVERSIBLE = "IRREVERSIBLE"    # Destructive filesystem operations, system changes, reboot


class TerminalErrorCode(str, Enum):
    """Structured error codes for terminal operations."""
    CONFIGURATION_ERROR = "CONFIGURATION_ERROR"
    WORKING_DIRECTORY_OUTSIDE_SANDBOX = "WORKING_DIRECTORY_OUTSIDE_SANDBOX"
    INVALID_WORKING_DIRECTORY = "INVALID_WORKING_DIRECTORY"
    UNSAFE_COMMAND = "UNSAFE_COMMAND"
    POLICY_VIOLATION = "POLICY_VIOLATION"
    CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
    COMMAND_NOT_FOUND = "COMMAND_NOT_FOUND"
    TIMEOUT = "TIMEOUT"
    EXECUTION_FAILED = "EXECUTION_FAILED"
    NOT_VERIFIED = "NOT_VERIFIED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    OUTPUT_TRUNCATED = "OUTPUT_TRUNCATED"
    OPERATION_FAILED = "OPERATION_FAILED"


class TerminalSecurityError(Exception):
    """Raised when an operation attempts to breach command policy or sandbox boundaries."""
    def __init__(self, code: TerminalErrorCode, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def sanitize_environment(base_env: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """
    Creates a sanitized environment dictionary by stripping sensitive tokens/credentials.
    """
    source = dict(base_env if base_env is not None else os.environ)
    sanitized: Dict[str, str] = {}

    for k, v in source.items():
        k_upper = k.upper()
        # Drop secret patterns
        if any(pattern in k_upper for pattern in SECRET_ENV_PATTERNS):
            continue
        sanitized[k] = v

    # Ensure safe execution defaults
    sanitized["PYTHONIOENCODING"] = "utf-8"
    sanitized["PYTHONUNBUFFERED"] = "1"
    return sanitized


def parse_and_validate_command(command: Union[str, List[str]]) -> List[str]:
    """
    Parses a command string or validates an argument array.
    Rejects shell operators, pipes, redirects, and empty commands.
    """
    if isinstance(command, str):
        raw = command.strip()
        if not raw:
            raise TerminalSecurityError(
                TerminalErrorCode.UNSAFE_COMMAND,
                "Command string cannot be empty.",
            )

        # Check raw string for forbidden operators before splitting
        for op in FORBIDDEN_SHELL_OPERATORS:
            if op in raw:
                raise TerminalSecurityError(
                    TerminalErrorCode.UNSAFE_COMMAND,
                    f"Shell operator '{op}' is not permitted.",
                )

        try:
            tokens = shlex.split(raw, posix=(sys.platform != "win32"))
        except ValueError as err:
            raise TerminalSecurityError(
                TerminalErrorCode.UNSAFE_COMMAND,
                f"Failed to parse command arguments: {err}",
            )
    elif isinstance(command, (list, tuple)):
        tokens = [str(t).strip() for t in command if str(t).strip()]
        if not tokens:
            raise TerminalSecurityError(
                TerminalErrorCode.UNSAFE_COMMAND,
                "Command argument list cannot be empty.",
            )
        # Check every token for operator injection
        for t in tokens:
            for op in FORBIDDEN_SHELL_OPERATORS:
                if op in t:
                    raise TerminalSecurityError(
                        TerminalErrorCode.UNSAFE_COMMAND,
                        f"Shell operator '{op}' in argument '{t}' is not permitted.",
                    )
    else:
        raise TerminalSecurityError(
            TerminalErrorCode.UNSAFE_COMMAND,
            f"Unsupported command input type: {type(command)}",
        )

    return tokens


class CommandPolicy:
    """
    Platform-aware command policy engine.
    Default-deny: only explicitly permitted commands and safe arguments execute.
    """

    ALLOWED_EXECUTABLES = {
        "python", "python.exe", "python3", "python3.exe",
        "git", "git.exe",
        "pytest", "pytest.exe",
        "node", "node.exe",
        "npm", "npm.cmd", "npm.exe",
    }

    # Prohibited shell interpreters and remote transfer utilities
    PROHIBITED_COMMANDS = {
        "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh", "pwsh.exe",
        "bash", "sh", "zsh", "wscript", "cscript", "mshta", "rundll32",
        "curl", "wget", "nc", "netcat", "ncat", "telnet", "ssh", "scp",
        "certutil", "bitsadmin", "reg", "regedit",
    }

    # Destructive commands that require explicit confirmation or rejection
    DESTRUCTIVE_COMMANDS = {
        "format", "diskpart", "shutdown", "reboot", "del", "rmdir", "rd",
        "rm", "mkfs", "dd",
    }

    @classmethod
    def classify(
        cls,
        cmd_tokens: List[str],
        working_dir: Path,
        allowed_roots: List[Path],
    ) -> Tuple[TerminalRiskLevel, bool, Optional[str]]:
        """
        Validates tokens against the policy and determines risk classification.
        Returns: (risk_level, is_allowed, rejection_reason)
        """
        if not cmd_tokens:
            return TerminalRiskLevel.LOW, False, "Empty command."

        exe_raw = cmd_tokens[0]
        exe_name = Path(exe_raw).name.lower()

        # Check if caller used sys.executable
        if Path(exe_raw).resolve() == Path(sys.executable).resolve():
            exe_name = "python"

        # 1. Reject explicitly prohibited shells / utilities
        if exe_name in cls.PROHIBITED_COMMANDS:
            return (
                TerminalRiskLevel.IRREVERSIBLE,
                False,
                f"Prohibited executable '{exe_name}': direct shell or remote transfer interpreters are forbidden.",
            )

        # 2. Check for destructive commands
        if exe_name in cls.DESTRUCTIVE_COMMANDS:
            return (
                TerminalRiskLevel.IRREVERSIBLE,
                True,  # Allowed ONLY with confirmation gate
                None,
            )

        # 3. Check allowed executables
        if exe_name not in cls.ALLOWED_EXECUTABLES:
            return (
                TerminalRiskLevel.LOW,
                False,
                f"Command '{exe_name}' is not in the allowed command policy (default-deny).",
            )

        args = cmd_tokens[1:]

        # 4. Check for path traversal in arguments
        for arg in args:
            # Check for directory traversal sequences
            if ".." in arg:
                # If it's a path candidate, test resolution
                candidate = (working_dir / arg).resolve()
                contained = any(candidate.is_relative_to(root) for root in allowed_roots)
                if not contained:
                    raise TerminalSecurityError(
                        TerminalErrorCode.WORKING_DIRECTORY_OUTSIDE_SANDBOX,
                        f"Path argument '{arg}' resolves outside allowed sandbox: {candidate}",
                    )

        # 5. Executable-specific policy checks
        if exe_name in ("python", "python.exe", "python3", "python3.exe"):
            # Prohibit arbitrary inline code execution
            if any(a == "-c" or a.startswith("-c") for a in args):
                return (
                    TerminalRiskLevel.HIGH,
                    False,
                    "Arbitrary inline execution ('python -c') is prohibited by command policy.",
                )
            # Prohibit interactive mode
            if "-i" in args:
                return (
                    TerminalRiskLevel.LOW,
                    False,
                    "Interactive Python shell ('python -i') is prohibited.",
                )
            # Version checks
            if args in (["--version"], ["-V"], ["-v"]):
                return TerminalRiskLevel.LOW, True, None
            # Module execution (e.g. -m pytest)
            if len(args) >= 2 and args[0] == "-m":
                mod = args[1].lower()
                if mod == "pytest":
                    return TerminalRiskLevel.MEDIUM, True, None
                elif mod in ("pip", "ensurepip"):
                    return TerminalRiskLevel.HIGH, True, None
                else:
                    return (
                        TerminalRiskLevel.MEDIUM,
                        False,
                        f"Python module execution for '-m {mod}' is not permitted.",
                    )
            # Script execution: verify script is within sandbox
            if args and not args[0].startswith("-"):
                script_path = (working_dir / args[0]).resolve()
                if not any(script_path.is_relative_to(r) for r in allowed_roots):
                    return (
                        TerminalRiskLevel.HIGH,
                        False,
                        f"Script path '{args[0]}' is outside sandbox: {script_path}",
                    )
                return TerminalRiskLevel.MEDIUM, True, None

            return TerminalRiskLevel.LOW, True, None

        if exe_name in ("pytest", "pytest.exe"):
            if args in (["--version"], ["-h"], ["--help"]):
                return TerminalRiskLevel.LOW, True, None
            return TerminalRiskLevel.MEDIUM, True, None

        if exe_name in ("git", "git.exe"):
            if not args:
                return TerminalRiskLevel.LOW, True, None
            sub = args[0].lower()
            if sub in ("status", "diff", "branch", "log", "show", "rev-parse", "--version", "describe"):
                return TerminalRiskLevel.LOW, True, None
            elif sub in ("checkout", "reset", "clean", "stash", "restore", "switch"):
                return TerminalRiskLevel.HIGH, True, None
            elif sub in ("push", "remote", "config"):
                return (
                    TerminalRiskLevel.IRREVERSIBLE,
                    False,
                    f"Git command 'git {sub}' is prohibited by security policy.",
                )
            else:
                return (
                    TerminalRiskLevel.MEDIUM,
                    False,
                    f"Git subcommand 'git {sub}' is not permitted.",
                )

        if exe_name in ("node", "node.exe"):
            if args in (["--version"], ["-v"]):
                return TerminalRiskLevel.LOW, True, None
            if any(a == "-e" or a.startswith("-e") for a in args):
                return (
                    TerminalRiskLevel.HIGH,
                    False,
                    "Arbitrary inline execution ('node -e') is prohibited.",
                )
            return TerminalRiskLevel.MEDIUM, True, None

        if exe_name in ("npm", "npm.cmd", "npm.exe"):
            if args in (["--version"], ["-v"]):
                return TerminalRiskLevel.LOW, True, None
            if args and args[0] in ("test", "run"):
                return TerminalRiskLevel.MEDIUM, True, None
            if args and args[0] in ("install", "i", "update", "add"):
                return TerminalRiskLevel.HIGH, True, None
            return (
                TerminalRiskLevel.MEDIUM,
                False,
                f"npm subcommand '{' '.join(args)}' is not permitted.",
            )

        return TerminalRiskLevel.LOW, True, None


_TERMINAL_KEYWORDS = [
    "run", "jalankan", "execute", "exec", "git", "npm", "node", "pip",
    "python", "terminal", "shell", "command", "cmd", "bash", "powershell",
    "pytest", "test", "tests", "status", "check status", "project status",
    "check the project status", "check project status", "version",
    "del /s", "rmdir", "format", "delete the project directory",
    "delete project directory", "delete project", "destructive",
    "cek", "check", "tampilkan folder kerja", "folder kerja", "pwd", "dir", "ls",
]


class TerminalCapability(BaseCapability):
    """
    Sandboxed, deterministic Terminal capability for PersonalBrain.
    """

    def __init__(
        self,
        allowed_working_roots: Optional[List[Union[str, Path]]] = None,
        default_timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
        max_timeout_seconds: int = MAX_TIMEOUT_SECONDS,
        max_output_bytes: int = MAX_OUTPUT_BYTES,
    ) -> None:
        self.default_timeout_seconds = default_timeout_seconds
        self.max_timeout_seconds = max_timeout_seconds
        self.max_output_bytes = max_output_bytes

        roots = allowed_working_roots
        if roots is None:
            env_root = os.environ.get("PCA_TERMINAL_ROOT") or os.environ.get("PCA_WORKSPACE")
            if env_root:
                roots = [env_root]

        if roots:
            self.allowed_working_roots: List[Path] = [Path(r).resolve() for r in roots]
            self._status = CapabilityStatus.AVAILABLE
        else:
            self.allowed_working_roots = []
            self._status = CapabilityStatus.NOT_IMPLEMENTED

    @property
    def name(self) -> str:
        return "terminal"

    @property
    def description(self) -> str:
        if self._status == CapabilityStatus.AVAILABLE:
            roots_str = ", ".join(str(r) for r in self.allowed_working_roots)
            return f"Sandboxed terminal execution inside: {roots_str}"
        return (
            "Controlled terminal execution: safe read-only commands, git status, "
            "version checks, and whitelisted dev commands. Destructive commands require confirmation. "
            "[NOT CONFIGURED - requires allowed workspace root]"
        )

    @property
    def status(self) -> CapabilityStatus:
        return self._status

    def matches(self, user_input: str) -> bool:
        lower = user_input.lower()
        # Browser URLs take precedence
        if any(u in lower for u in ["http://", "https://"]):
            return False
        # Pure filesystem read/file queries without run/test intent
        if any(kw in lower for kw in [
            "baca file", "create folder", "buat folder", "hapus file", "salin file",
            "cari file", "cari folder", "buka file", "open file",
        ]):
            return False
        if re.search(r"\b(?:cek|check)\s+(?:python|git|node|npm|pip|version|status|versi)\b", lower):
            return True
        return any(kw in lower for kw in _TERMINAL_KEYWORDS)

    # -----------------------------------------------------------------------
    # Sandbox Validation
    # -----------------------------------------------------------------------

    def _validate_working_directory(
        self,
        target_dir: Optional[Union[str, Path]] = None,
    ) -> Path:
        """
        Validates that the working directory exists, is a directory,
        and is strictly contained inside allowed_working_roots.
        """
        if not self.allowed_working_roots:
            raise TerminalSecurityError(
                TerminalErrorCode.CONFIGURATION_ERROR,
                "No safe working root configured for terminal capability.",
            )

        if target_dir is None or not str(target_dir).strip():
            candidate = self.allowed_working_roots[0]
        else:
            raw_str = str(target_dir).strip()
            # Reject UNC / network paths
            if raw_str.startswith(("//", "\\\\")):
                raise TerminalSecurityError(
                    TerminalErrorCode.WORKING_DIRECTORY_OUTSIDE_SANDBOX,
                    f"UNC/network paths not permitted: {raw_str}",
                )
            p = Path(raw_str)
            if not p.is_absolute():
                candidate = (self.allowed_working_roots[0] / p).resolve()
            else:
                candidate = p.resolve()

        # Strict containment
        contained = False
        for root in self.allowed_working_roots:
            try:
                candidate.relative_to(root)
                contained = True
                break
            except ValueError:
                continue

        if not contained:
            raise TerminalSecurityError(
                TerminalErrorCode.WORKING_DIRECTORY_OUTSIDE_SANDBOX,
                f"Working directory '{target_dir}' resolves outside allowed sandbox: {candidate}",
            )

        if not candidate.exists() or not candidate.is_dir():
            raise TerminalSecurityError(
                TerminalErrorCode.INVALID_WORKING_DIRECTORY,
                f"Working directory does not exist or is not a directory: {candidate}",
            )

        return candidate

    # -----------------------------------------------------------------------
    # Core Operations
    # -----------------------------------------------------------------------

    def get_working_directory(self) -> Dict[str, Any]:
        """Returns the primary allowed working directory and roots."""
        if not self.allowed_working_roots:
            return {
                "operation": "GET_WORKING_DIRECTORY",
                "status": TerminalErrorCode.CONFIGURATION_ERROR.value,
                "working_directory": None,
                "allowed_working_roots": [],
                "verified": False,
                "error": "No safe working roots configured.",
            }
        primary = str(self.allowed_working_roots[0])
        return {
            "operation": "GET_WORKING_DIRECTORY",
            "status": "VERIFIED",
            "working_directory": primary,
            "allowed_working_roots": [str(r) for r in self.allowed_working_roots],
            "verified": True,
            "error": None,
        }

    def get_environment_info(self) -> Dict[str, Any]:
        """Returns sanitized platform and runtime environment information."""
        sanitized = sanitize_environment()
        return {
            "operation": "GET_ENVIRONMENT_INFO",
            "status": "VERIFIED",
            "platform": sys.platform,
            "python_executable": sys.executable,
            "python_version": sys.version.split()[0],
            "allowed_working_roots": [str(r) for r in self.allowed_working_roots],
            "sanitized_env_keys": sorted(list(sanitized.keys())),
            "verified": True,
            "error": None,
        }

    def check_command(
        self,
        command: Union[str, List[str]],
        working_directory: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """
        Validates command safety, sandbox containment, and required risk/confirmation
        without executing the process.
        """
        try:
            cwd = self._validate_working_directory(working_directory)
            tokens = parse_and_validate_command(command)
            risk, allowed, reason = CommandPolicy.classify(
                tokens, cwd, self.allowed_working_roots
            )

            confirmation_required = risk in (TerminalRiskLevel.HIGH, TerminalRiskLevel.IRREVERSIBLE)

            return {
                "operation": "CHECK_COMMAND",
                "command": tokens,
                "working_directory": str(cwd),
                "allowed": allowed,
                "risk": risk.value,
                "confirmation_required": confirmation_required,
                "reason": reason,
                "status": "VERIFIED" if allowed else TerminalErrorCode.POLICY_VIOLATION.value,
                "verified": allowed,
            }
        except TerminalSecurityError as sec_err:
            return {
                "operation": "CHECK_COMMAND",
                "command": command if isinstance(command, list) else [command],
                "working_directory": str(working_directory) if working_directory else None,
                "allowed": False,
                "risk": TerminalRiskLevel.LOW.value,
                "confirmation_required": False,
                "status": sec_err.code.value,
                "verified": False,
                "error": sec_err.message,
            }

    def run_command(
        self,
        command: Union[str, List[str]],
        working_directory: Optional[Union[str, Path]] = None,
        confirmed: bool = False,
        timeout_seconds: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Executes a controlled command within the sandbox (Observe -> Act -> Observe -> Verify).
        """
        tokens: List[str] = []
        validated_cwd: Optional[Path] = None

        # 1. Precondition Observation
        try:
            validated_cwd = self._validate_working_directory(working_directory)
            tokens = parse_and_validate_command(command)
            # Policy & Risk Check
            risk, allowed, reason = CommandPolicy.classify(
                tokens, validated_cwd, self.allowed_working_roots
            )
        except TerminalSecurityError as sec_err:
            return {
                "operation": "RUN_COMMAND",
                "command": tokens or (command if isinstance(command, list) else [str(command)]),
                "status": sec_err.code.value,
                "exit_code": None,
                "stdout": "",
                "stderr": "",
                "timed_out": False,
                "stdout_truncated": False,
                "stderr_truncated": False,
                "working_directory": str(validated_cwd) if validated_cwd else None,
                "risk": TerminalRiskLevel.LOW.value,
                "verified": False,
                "error": sec_err.message,
            }

        if not allowed:
            return {
                "operation": "RUN_COMMAND",
                "command": tokens,
                "status": TerminalErrorCode.POLICY_VIOLATION.value,
                "exit_code": None,
                "stdout": "",
                "stderr": "",
                "timed_out": False,
                "stdout_truncated": False,
                "stderr_truncated": False,
                "working_directory": str(validated_cwd),
                "risk": risk.value,
                "verified": False,
                "error": reason or "Command rejected by command policy.",
            }

        # Confirmation Gate for elevated risk
        if risk in (TerminalRiskLevel.HIGH, TerminalRiskLevel.IRREVERSIBLE) and not confirmed:
            logger.warning(
                "Blocked unconfirmed %s risk terminal command: %s",
                risk.value,
                tokens,
            )
            return {
                "operation": "RUN_COMMAND",
                "command": tokens,
                "status": TerminalErrorCode.CONFIRMATION_REQUIRED.value,
                "exit_code": None,
                "stdout": "",
                "stderr": "",
                "timed_out": False,
                "stdout_truncated": False,
                "stderr_truncated": False,
                "working_directory": str(validated_cwd),
                "risk": risk.value,
                "verified": False,
                "error": (
                    f"Explicit confirmation (confirmed=True) required for "
                    f"{risk.value} risk terminal command."
                ),
            }

        # Resolve timeout
        requested_timeout = timeout_seconds if timeout_seconds is not None else self.default_timeout_seconds
        effective_timeout = min(max(1, requested_timeout), self.max_timeout_seconds)

        # Sanitized Environment
        env = sanitize_environment()

        # 2. Act: Process Execution (Strictly shell=False)
        try:
            # Normalize binary path on Windows if needed
            exec_candidate = tokens[0]
            is_frozen = getattr(sys, "frozen", False)
            # Replace 'python' or 'python3' with sys.executable only if not in a packaged frozen bundle
            if exec_candidate in ("python", "python3"):
                if not is_frozen and sys.executable:
                    effective_tokens = [sys.executable] + tokens[1:]
                else:
                    py_path = shutil.which("python") or shutil.which("python3") or "python"
                    effective_tokens = [py_path] + tokens[1:]
            else:
                effective_tokens = tokens

            proc = subprocess.run(
                effective_tokens,
                cwd=str(validated_cwd),
                env=env,
                shell=False,
                timeout=effective_timeout,
                capture_output=True,
                text=True,
                errors="replace",
            )

            # 3. Postcondition Observation & Resource Limits
            stdout = proc.stdout or ""
            stderr = proc.stderr or ""
            stdout_truncated = False
            stderr_truncated = False

            if len(stdout.encode("utf-8", errors="replace")) > self.max_output_bytes:
                stdout = stdout[: self.max_output_bytes] + "\n... [TRUNCATED BY RESOURCE LIMIT]"
                stdout_truncated = True

            if len(stderr.encode("utf-8", errors="replace")) > self.max_output_bytes:
                stderr = stderr[: self.max_output_bytes] + "\n... [TRUNCATED BY RESOURCE LIMIT]"
                stderr_truncated = True

            # 4. Honest Verification
            verified = (proc.returncode == 0)
            status_str = "VERIFIED" if verified else "FAILED"

            return {
                "operation": "RUN_COMMAND",
                "command": tokens,
                "status": status_str,
                "exit_code": proc.returncode,
                "stdout": stdout,
                "stderr": stderr,
                "output": (stdout + ("\n" + stderr if stderr else "")).strip(),
                "timed_out": False,
                "stdout_truncated": stdout_truncated,
                "stderr_truncated": stderr_truncated,
                "working_directory": str(validated_cwd),
                "risk": risk.value,
                "verified": verified,
                "error": None if verified else f"Process exited with non-zero code {proc.returncode}.",
            }

        except subprocess.TimeoutExpired as tex:
            logger.warning("Command '%s' timed out after %s seconds", tokens, effective_timeout)
            raw_out = tex.stdout.decode("utf-8", errors="replace") if isinstance(tex.stdout, bytes) else (tex.stdout or "")
            raw_err = tex.stderr.decode("utf-8", errors="replace") if isinstance(tex.stderr, bytes) else (tex.stderr or "")
            return {
                "operation": "RUN_COMMAND",
                "command": tokens,
                "status": TerminalErrorCode.TIMEOUT.value,
                "exit_code": None,
                "stdout": raw_out,
                "stderr": raw_err,
                "timed_out": True,
                "stdout_truncated": False,
                "stderr_truncated": False,
                "working_directory": str(validated_cwd),
                "risk": risk.value,
                "verified": False,
                "error": f"Command timed out after {effective_timeout} seconds.",
            }

        except FileNotFoundError:
            return {
                "operation": "RUN_COMMAND",
                "command": tokens,
                "status": TerminalErrorCode.COMMAND_NOT_FOUND.value,
                "exit_code": None,
                "stdout": "",
                "stderr": "",
                "timed_out": False,
                "stdout_truncated": False,
                "stderr_truncated": False,
                "working_directory": str(validated_cwd),
                "risk": risk.value,
                "verified": False,
                "error": f"Command executable not found on system PATH: '{tokens[0]}'.",
            }

        except PermissionError as perr:
            return {
                "operation": "RUN_COMMAND",
                "command": tokens,
                "status": TerminalErrorCode.PERMISSION_DENIED.value,
                "exit_code": None,
                "stdout": "",
                "stderr": "",
                "timed_out": False,
                "stdout_truncated": False,
                "stderr_truncated": False,
                "working_directory": str(validated_cwd),
                "risk": risk.value,
                "verified": False,
                "error": str(perr),
            }

        except Exception as e:
            return {
                "operation": "RUN_COMMAND",
                "command": tokens,
                "status": TerminalErrorCode.OPERATION_FAILED.value,
                "exit_code": None,
                "stdout": "",
                "stderr": "",
                "timed_out": False,
                "stdout_truncated": False,
                "stderr_truncated": False,
                "working_directory": str(validated_cwd),
                "risk": risk.value,
                "verified": False,
                "error": str(e),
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
        Executes a terminal task submitted through PersonalBrain.
        """
        if self._status == CapabilityStatus.NOT_IMPLEMENTED:
            raise NotImplementedError(
                "TerminalCapability is not configured with an allowed working root "
                "(e.g. PCA_TERMINAL_ROOT or PCA_WORKSPACE). "
                "Configure a workspace root to enable terminal command execution."
            )

        await event_bus.emit(BrainEvent(
            task_id=task.task_id,
            type=BrainEventType.EXECUTION_STARTED,
            data={"capability": "terminal"},
        ))

        ctx = task.context or {}
        command = ctx.get("command")
        cwd = ctx.get("working_directory") or ctx.get("cwd")
        confirmed = ctx.get("confirmed", False)
        timeout_seconds = ctx.get("timeout_seconds")

        # Heuristic command parser if context is not explicitly structured
        if not command:
            lower = task.user_input.lower()
            if any(k in lower for k in ["git status", "check the project status", "check project status"]):
                command = ["git", "status"]
            elif any(k in lower for k in ["run the filesystem tests", "run filesystem tests"]):
                command = [sys.executable, "-m", "pytest", "tests/test_filesystem_capability_step5.py"]
            elif "pytest" in lower:
                match = re.search(r"pytest\s+([^\s]+)", task.user_input)
                if match:
                    command = [sys.executable, "-m", "pytest", match.group(1)]
                else:
                    command = [sys.executable, "-m", "pytest"]
            elif any(k in lower for k in ["delete the project directory", "delete project"]):
                command = ["rmdir", "/s", "/q", "project"]
            elif any(k in lower for k in ["cek python", "check python", "python --version", "python -v", "python -version", "cek versi python", "check python version"]):
                command = [sys.executable, "--version"]
            elif any(k in lower for k in ["cek git", "check git", "git --version", "git -v"]):
                command = ["git", "--version"]
            elif any(k in lower for k in ["tampilkan folder kerja", "folder kerja", "working directory", "pwd"]):
                command = ["cmd.exe", "/c", "cd"] if sys.platform == "win32" else ["pwd"]
            elif "node --version" in lower:
                command = ["node", "--version"]
            elif "npm test" in lower:
                command = ["npm", "test"]
            elif lower.startswith("run "):
                command = task.user_input[4:].strip()
            else:
                command = task.user_input

        result = self.run_command(
            command=command,
            working_directory=cwd,
            confirmed=confirmed,
            timeout_seconds=timeout_seconds,
        )

        is_verified = result.get("verified", False)
        verification = {
            "verified": is_verified,
            "method": "terminal_process_exit_code_observation",
            "evidence": {
                "operation": result.get("operation"),
                "status": result.get("status"),
                "exit_code": result.get("exit_code"),
                "error": result.get("error"),
            },
        }

        await event_bus.emit(BrainEvent(
            task_id=task.task_id,
            type=BrainEventType.EXECUTION_COMPLETED,
            data={
                "capability": "terminal",
                "status": result.get("status"),
                "verified": is_verified,
            },
        ))

        return result, verification
