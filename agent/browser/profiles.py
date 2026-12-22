"""
Browser profile discovery and management for PCA (Google Chrome & Microsoft Edge).
Discovers profiles by safely parsing Local State JSON caches on Windows.
Strictly reads high-level display metadata and avoids private credential stores.
"""

from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("PCA.BrowserProfiles")


@dataclass
class BrowserProfile:
    """Represents a discovered user browser profile."""
    profile_dir: str
    display_name: str
    browser: str
    user_data_path: str
    email: Optional[str] = None
    avatar: Optional[str] = None
    is_default: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "profile_dir": self.profile_dir,
            "display_name": self.display_name,
            "browser": self.browser,
            "user_data_path": self.user_data_path,
            "email": self.email,
            "avatar": self.avatar,
            "is_default": self.is_default,
        }


class BrowserProfileManager:
    """
    Manages non-invasive discovery of Google Chrome and Microsoft Edge user profiles.
    """

    CHROME_REL_DIR = ("Google", "Chrome", "User Data")
    EDGE_REL_DIR = ("Microsoft", "Edge", "User Data")

    def __init__(self, local_appdata: Optional[str] = None) -> None:
        self.local_appdata = local_appdata or os.environ.get(
            "LOCALAPPDATA",
            str(Path.home() / "AppData" / "Local"),
        )

    def _get_user_data_dir(self, browser: str) -> Path:
        base = Path(self.local_appdata)
        if browser.lower() in ("edge", "msedge"):
            return base.joinpath(*self.EDGE_REL_DIR)
        return base.joinpath(*self.CHROME_REL_DIR)

    def list_profiles(self, browser: Optional[str] = None) -> List[BrowserProfile]:
        """
        Discovers all available user profiles for the specified browser (or both).
        """
        targets = []
        if not browser or browser.lower() == "all":
            targets = ["chrome", "edge"]
        else:
            b_norm = "edge" if browser.lower() in ("edge", "msedge") else "chrome"
            targets = [b_norm]

        discovered: List[BrowserProfile] = []
        for b in targets:
            discovered.extend(self._discover_for_browser(b))
        return discovered

    def _discover_for_browser(self, browser: str) -> List[BrowserProfile]:
        user_data = self._get_user_data_dir(browser)
        local_state_file = user_data / "Local State"

        if not local_state_file.exists():
            logger.debug("Local State not found at %s", local_state_file)
            return []

        try:
            with open(local_state_file, "r", encoding="utf-8") as f:
                state_data = json.load(f)
        except Exception as exc:
            logger.warning("Failed to parse Local State for %s: %s", browser, exc)
            return []

        info_cache = state_data.get("profile", {}).get("info_cache", {})
        if not isinstance(info_cache, dict):
            return []

        profiles: List[BrowserProfile] = []
        for p_dir, p_info in info_cache.items():
            if not isinstance(p_info, dict):
                continue

            name = p_info.get("name") or p_dir
            email = p_info.get("user_name") or None
            avatar = p_info.get("avatar_icon") or None
            is_def = (p_dir == "Default")

            profile = BrowserProfile(
                profile_dir=p_dir,
                display_name=str(name),
                browser=browser,
                user_data_path=str(user_data),
                email=str(email) if email else None,
                avatar=str(avatar) if avatar else None,
                is_default=is_def,
            )
            profiles.append(profile)

        # Sort profiles: Default first, then alphabetically by display name
        profiles.sort(key=lambda p: (not p.is_default, p.display_name.lower()))
        return profiles

    def find_profile(self, query: str, browser: Optional[str] = None) -> Optional[BrowserProfile]:
        """
        Finds a profile matching the query string by display name or directory name.
        """
        if not query:
            return None

        q = query.strip().lower()
        candidates = self.list_profiles(browser)

        # Exact match on display name or directory
        for p in candidates:
            if p.display_name.lower() == q or p.profile_dir.lower() == q:
                return p

        # Substring match
        for p in candidates:
            if q in p.display_name.lower() or (p.email and q in p.email.lower()):
                return p

        return None

    def get_default_profile(self, browser: str = "chrome") -> Optional[BrowserProfile]:
        """Returns the default profile for the given browser."""
        profiles = self.list_profiles(browser)
        for p in profiles:
            if p.is_default:
                return p
        return profiles[0] if profiles else None
