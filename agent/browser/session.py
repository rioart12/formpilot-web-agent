"""
Browser session persistence for PCA multi-action execution.
Maintains active browser processes and contextual state across sequential subtasks.
"""

import asyncio
from dataclasses import dataclass, field
import logging
import os
import subprocess
import time
from typing import Any, Dict, List, Optional

from agent.browser.profiles import BrowserProfile, BrowserProfileManager

logger = logging.getLogger("PCA.BrowserSession")


@dataclass
class BrowserSessionState:
    session_id: str
    browser: str
    profile: Optional[BrowserProfile] = None
    current_url: Optional[str] = None
    opened_at: float = field(default_factory=time.time)
    last_activity_at: float = field(default_factory=time.time)
    process: Optional[Any] = None
    tab_count: int = 1
    history: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "browser": self.browser,
            "profile": self.profile.to_dict() if self.profile else None,
            "current_url": self.current_url,
            "opened_at": self.opened_at,
            "last_activity_at": self.last_activity_at,
            "tab_count": self.tab_count,
            "history_count": len(self.history),
        }


class BrowserSessionManager:
    """
    Coordinates persistent browser sessions across multi-step execution plans.
    Prevents redundant process spawns and preserves session context.
    """

    CHROME_EXE_PATHS = [
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    ]

    EDGE_EXE_PATHS = [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
    ]

    def __init__(self, profile_manager: Optional[BrowserProfileManager] = None) -> None:
        self.profile_manager = profile_manager or BrowserProfileManager()
        self.active_session: Optional[BrowserSessionState] = None
        self._lock = asyncio.Lock()

    def find_browser_executable(self, browser: str = "chrome") -> Optional[str]:
        """Locates the installed browser executable on the Windows host."""
        paths = self.EDGE_EXE_PATHS if browser.lower() in ("edge", "msedge") else self.CHROME_EXE_PATHS
        for p in paths:
            if os.path.isfile(p):
                return p
        return None

    def is_browser_installed(self, browser: str = "chrome") -> bool:
        return self.find_browser_executable(browser) is not None

    async def get_or_create_session(
        self,
        browser: str = "chrome",
        profile_query: Optional[str] = None,
        initial_url: Optional[str] = None,
    ) -> BrowserSessionState:
        """
        Retrieves existing active session or launches a new browser instance.
        """
        async with self._lock:
            # Check if active session matches requested browser and is still alive
            if self.active_session and self.active_session.browser.lower() == browser.lower():
                # Check process liveness if subprocess was retained
                if self.active_session.process is None or self.active_session.process.poll() is None:
                    self.active_session.last_activity_at = time.time()
                    if initial_url and initial_url != self.active_session.current_url:
                        self.active_session.current_url = initial_url
                        self.active_session.history.append(initial_url)
                    return self.active_session

            # Create new session
            session_id = f"BSESS_{int(time.time())}"
            target_profile = None
            if profile_query:
                target_profile = self.profile_manager.find_profile(profile_query, browser)

            exe_path = self.find_browser_executable(browser)
            proc = None

            if exe_path:
                cmd = [exe_path]
                if target_profile:
                    cmd.append(f"--profile-directory={target_profile.profile_dir}")
                if initial_url:
                    cmd.append(initial_url)
                else:
                    cmd.append("about:blank")

                try:
                    proc = subprocess.Popen(cmd)
                    logger.info("Launched browser process PID=%s: %s", proc.pid, cmd)
                except Exception as exc:
                    logger.warning("Subprocess launch failed for %s: %s", exe_path, exc)

            new_session = BrowserSessionState(
                session_id=session_id,
                browser=browser,
                profile=target_profile,
                current_url=initial_url,
                process=proc,
                history=[initial_url] if initial_url else [],
            )
            self.active_session = new_session
            return new_session

    async def close_session(self) -> bool:
        """Closes the active session if one exists."""
        async with self._lock:
            if not self.active_session:
                return False

            proc = self.active_session.process
            if proc and proc.poll() is None:
                try:
                    proc.terminate()
                    logger.info("Terminated browser process PID=%s", proc.pid)
                except Exception:
                    pass

            self.active_session = None
            return True

    def get_status(self) -> Dict[str, Any]:
        """Returns browser session and installation telemetry."""
        return {
            "has_active_session": self.active_session is not None,
            "active_session": self.active_session.to_dict() if self.active_session else None,
            "chrome_installed": self.is_browser_installed("chrome"),
            "edge_installed": self.is_browser_installed("edge"),
        }
