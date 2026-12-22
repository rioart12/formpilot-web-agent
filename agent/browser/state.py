"""
Browser process and runtime state observer for PCA.
Monitors live browser processes and prevents simulated success in production environments.
"""

from dataclasses import dataclass
import logging
import os
from typing import Any, Dict, List, Optional

try:
    import psutil
except ImportError:
    psutil = None

logger = logging.getLogger("PCA.BrowserState")


@dataclass
class BrowserProcessInfo:
    pid: int
    name: str
    cmdline: List[str]
    cpu_percent: float
    memory_mb: float


class BrowserStateObserver:
    """
    Observes running browser processes and verifies authentic browser execution.
    Enforces honest status reporting when browsers cannot be contacted.
    """

    SUPPORTED_BINARIES = {"chrome.exe", "msedge.exe", "chromium.exe", "firefox.exe"}

    @classmethod
    def find_running_browsers(cls) -> List[BrowserProcessInfo]:
        """Scans host processes for active browser instances."""
        if psutil is None:
            return []

        browsers: List[BrowserProcessInfo] = []
        for proc in psutil.process_iter(["pid", "name", "cmdline", "memory_info"]):
            try:
                pname = (proc.info["name"] or "").lower()
                if pname in cls.SUPPORTED_BINARIES:
                    mem_mb = 0.0
                    if proc.info.get("memory_info"):
                        mem_mb = round(proc.info["memory_info"].rss / (1024 * 1024), 2)

                    cmdline = proc.info.get("cmdline") or []
                    browsers.append(
                        BrowserProcessInfo(
                            pid=proc.info["pid"],
                            name=proc.info["name"],
                            cmdline=cmdline,
                            cpu_percent=0.0,
                            memory_mb=mem_mb,
                        )
                    )
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        return browsers

    @classmethod
    def is_browser_running(cls, browser: str = "chrome") -> bool:
        """Checks if at least one process of the given browser is running."""
        target_bin = "msedge.exe" if browser.lower() in ("edge", "msedge") else "chrome.exe"
        running = cls.find_running_browsers()
        return any(p.name.lower() == target_bin for p in running)

    @classmethod
    def verify_browser_execution(
        cls,
        operation_succeeded: bool,
        demo_mode: bool = False,
        error_context: Optional[str] = None,
    ) -> tuple[bool, str, Dict[str, Any]]:
        """
        Validates whether browser execution was real or failed.
        In production mode (demo_mode=False), never masks execution failure.
        """
        if not operation_succeeded:
            if not demo_mode:
                return (
                    False,
                    "BROWSER_UNAVAILABLE",
                    {"error": error_context or "Browser failed to launch or navigate in production mode."},
                )
            else:
                return (
                    True,
                    "SIMULATED_DEMO",
                    {"note": "Demo fallback active (demo_mode=True)."},
                )

        return (
            True,
            "VERIFIED",
            {"status": "Browser operation completed and verified."},
        )
