"""
Browser automation, profiles, and state package for PCA.
"""

from agent.browser.profiles import BrowserProfile, BrowserProfileManager
from agent.browser.session import BrowserSessionManager, BrowserSessionState
from agent.browser.state import BrowserProcessInfo, BrowserStateObserver

__all__ = [
    "BrowserProfile",
    "BrowserProfileManager",
    "BrowserSessionManager",
    "BrowserSessionState",
    "BrowserProcessInfo",
    "BrowserStateObserver",
]
