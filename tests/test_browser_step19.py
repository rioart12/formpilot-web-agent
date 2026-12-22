"""
Step 19 Test Suite: Browser Profile Discovery, Persistent Sessions, and State Observation.
"""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from agent.browser.profiles import BrowserProfile, BrowserProfileManager
from agent.browser.session import BrowserSessionManager
from agent.browser.state import BrowserStateObserver


@pytest.fixture
def mock_local_appdata(tmp_path):
    """Creates a temporary mock Local State structure for Chrome and Edge."""
    chrome_dir = tmp_path / "Google" / "Chrome" / "User Data"
    chrome_dir.mkdir(parents=True, exist_ok=True)
    chrome_local_state = {
        "profile": {
            "info_cache": {
                "Default": {"name": "Work", "user_name": "worker@company.com", "avatar_icon": "icon1"},
                "Profile 1": {"name": "Personal", "user_name": "personal@gmail.com", "avatar_icon": "icon2"},
            }
        }
    }
    with open(chrome_dir / "Local State", "w", encoding="utf-8") as f:
        json.dump(chrome_local_state, f)

    edge_dir = tmp_path / "Microsoft" / "Edge" / "User Data"
    edge_dir.mkdir(parents=True, exist_ok=True)
    edge_local_state = {
        "profile": {
            "info_cache": {
                "Default": {"name": "Edge Default", "user_name": "edge_user@msn.com"},
            }
        }
    }
    with open(edge_dir / "Local State", "w", encoding="utf-8") as f:
        json.dump(edge_local_state, f)

    return str(tmp_path)


def test_browser_profile_discovery(mock_local_appdata):
    """Verifies non-invasive discovery of profiles from Local State cache."""
    mgr = BrowserProfileManager(local_appdata=mock_local_appdata)
    profiles = mgr.list_profiles("chrome")
    assert len(profiles) == 2

    # Check Default profile
    default_p = next(p for p in profiles if p.is_default)
    assert default_p.display_name == "Work"
    assert default_p.email == "worker@company.com"
    assert default_p.browser == "chrome"

    # Check finding profile by name query
    p_personal = mgr.find_profile("Personal", "chrome")
    assert p_personal is not None
    assert p_personal.profile_dir == "Profile 1"

    # Check edge profiles
    edge_profiles = mgr.list_profiles("edge")
    assert len(edge_profiles) == 1
    assert edge_profiles[0].display_name == "Edge Default"


@pytest.mark.asyncio
async def test_browser_session_persistence(mock_local_appdata):
    """
    Verifies that BrowserSessionManager reuses the active session
    across multiple subtasks rather than restarting processes.
    """
    mgr = BrowserProfileManager(local_appdata=mock_local_appdata)
    session_mgr = BrowserSessionManager(profile_manager=mgr)

    # Mock finding browser executable and subprocess
    with patch.object(session_mgr, "find_browser_executable", return_value="C:\\Fake\\chrome.exe"):
        mock_proc = MagicMock()
        mock_proc.pid = 9999
        mock_proc.poll.return_value = None  # Process is running

        with patch("subprocess.Popen", return_value=mock_proc) as mock_popen:
            # Subtask 1: Buka Chrome
            s1 = await session_mgr.get_or_create_session(browser="chrome", initial_url="about:blank")
            assert s1.session_id is not None
            assert mock_popen.call_count == 1

            # Subtask 2: Buka google.com in the SAME session
            s2 = await session_mgr.get_or_create_session(browser="chrome", initial_url="https://google.com")
            assert s2.session_id == s1.session_id
            assert mock_popen.call_count == 1  # No duplicate process spawn!
            assert s2.current_url == "https://google.com"
            assert "https://google.com" in s2.history

            # Subtask 3: Close session
            closed = await session_mgr.close_session()
            assert closed
            assert not session_mgr.active_session


def test_browser_state_observer_production_verification():
    """
    Verifies that BrowserStateObserver enforces honest failure reporting
    (BROWSER_UNAVAILABLE) when execution fails in production mode (demo_mode=False).
    """
    # In production mode (demo_mode=False), failure must NOT be disguised as success
    ok, status, details = BrowserStateObserver.verify_browser_execution(
        operation_succeeded=False,
        demo_mode=False,
        error_context="Playwright and Chrome binary not reachable",
    )
    assert not ok
    assert status == "BROWSER_UNAVAILABLE"
    assert "error" in details

    # In demo mode, simulated state is permitted with honest note
    ok_demo, status_demo, details_demo = BrowserStateObserver.verify_browser_execution(
        operation_succeeded=False,
        demo_mode=True,
    )
    assert ok_demo
    assert status_demo == "SIMULATED_DEMO"
