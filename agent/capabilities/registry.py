"""
CapabilityRegistry: catalogue of all registered capabilities.

PersonalBrain queries this registry to:
1. Enumerate available capabilities.
2. Select the best-matching capability for a given user input.

The registry does NOT execute anything.
Selection logic is intentionally simple in Step 2 (keyword matching).
Later steps will add semantic routing, multi-capability planning, etc.
"""

import logging
from typing import Dict, List, Optional

from agent.brain.models import CapabilityInfo, CapabilityStatus
from agent.capabilities.base import BaseCapability
from agent.capabilities.browser_capability import BrowserCapability
from agent.capabilities.desktop_app_capability import DesktopAppCapability
from agent.capabilities.filesystem_capability import FilesystemCapability
from agent.capabilities.terminal_capability import TerminalCapability

logger = logging.getLogger("PCA.CapabilityRegistry")


class CapabilityRegistry:
    """
    Holds all registered capabilities and routes tasks to the right one.

    Built-in capabilities:
        browser      - AVAILABLE (web automation via FormPilot)
        filesystem   - AVAILABLE (sandboxed filesystem operations)
        terminal     - AVAILABLE (sandboxed terminal command execution)
        desktop_app  - AVAILABLE (Windows desktop application discovery and launch)
    """

    def __init__(self) -> None:
        self._capabilities: Dict[str, BaseCapability] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        for cap in [BrowserCapability(), FilesystemCapability(), TerminalCapability(), DesktopAppCapability()]:
            self._capabilities[cap.name] = cap
            logger.debug("Registered capability: %s [%s]", cap.name, cap.status.value)

    def register(self, capability: BaseCapability) -> None:
        """Register a custom capability. Overwrites if name already exists."""
        self._capabilities[capability.name] = capability
        logger.info("Registered capability: %s [%s]", capability.name, capability.status.value)

    def get(self, name: str) -> Optional[BaseCapability]:
        """Return the capability by name, or None if not registered."""
        return self._capabilities.get(name)

    def list_all(self) -> List[CapabilityInfo]:
        """Return metadata for all registered capabilities."""
        return [
            CapabilityInfo(
                name=cap.name,
                description=cap.description,
                status=cap.status,
                handled_keywords=getattr(cap, "_BROWSER_KEYWORDS", [])
                    or getattr(cap, "_keywords", []),
            )
            for cap in self._capabilities.values()
        ]

    def list_available(self) -> List[CapabilityInfo]:
        """Return metadata for all registered capabilities that are currently AVAILABLE."""
        return [cap for cap in self.list_all() if cap.status == CapabilityStatus.AVAILABLE]

    def select(self, user_input: str) -> Optional[BaseCapability]:
        """
        Return the best-matching AVAILABLE capability for the given input.

        Selection order (Step 2):
        1. Check each AVAILABLE capability's matches() method.
        2. Return the first match.
        3. If nothing matches but browser capability is available, return it
           as the conservative default (most tasks in Step 2 are browser tasks).
        4. If no AVAILABLE capability matches, return None.

        This will be replaced by a proper planner in Step 6.
        """
        available = [
            cap for cap in self._capabilities.values()
            if cap.status == CapabilityStatus.AVAILABLE
        ]

        # Specific capability priority: specialized domains (terminal, filesystem, desktop_app)
        # evaluated before broad keyword matching in browser.
        priority_order = ["terminal", "filesystem", "desktop_app", "browser"]
        for cap_name in priority_order:
            cap = self._capabilities.get(cap_name)
            if cap and cap.status == CapabilityStatus.AVAILABLE and cap.matches(user_input):
                logger.info(
                    "Capability selected: %s (priority match for input: %.60s…)",
                    cap.name,
                    user_input,
                )
                return cap

        for cap in available:
            if cap.name not in priority_order and cap.matches(user_input):
                return cap

        # Conservative default: browser if nothing else matches
        browser = self._capabilities.get("browser")
        if browser and browser.status == CapabilityStatus.AVAILABLE:
            logger.info(
                "No specific match found; defaulting to browser capability for input: %.60s…",
                user_input,
            )
            return browser

        logger.warning("No AVAILABLE capability found for input: %.60s…", user_input)
        return None

    def select_not_implemented(self, user_input: str) -> Optional[BaseCapability]:
        """
        Return a NOT_IMPLEMENTED capability that matches, if any.
        Used by PersonalBrain to give the user a specific "coming soon" message.
        """
        for cap in self._capabilities.values():
            if cap.status == CapabilityStatus.NOT_IMPLEMENTED and cap.matches(user_input):
                return cap
        return None
