"""
Step 19 Test Suite: Real Filesystem Awareness, Authorized Roots, and Forbidden System Directories.
"""

from pathlib import Path
from unittest.mock import patch
import pytest

from agent.capabilities.filesystem_capability import (
    FilesystemCapability,
    FilesystemErrorCode,
    FilesystemSecurityError,
)
from agent.capabilities.filesystem_roots import (
    AuthorizedRootsManager,
    discover_default_user_roots,
    is_forbidden_system_path,
)


def test_is_forbidden_system_path_blocks_critical_windows_folders():
    """Verifies that Windows system and credential directories are strictly forbidden."""
    forbidden_samples = [
        r"C:\Windows\System32",
        r"C:\Program Files\Common Files",
        r"C:\Program Files (x86)\Internet Explorer",
        str(Path.home() / ".ssh" / "id_ed25519"),
        str(Path.home() / ".aws" / "credentials"),
        str(Path.home() / "AppData" / "Roaming"),
    ]
    for sample in forbidden_samples:
        is_forb, reason = is_forbidden_system_path(sample)
        assert is_forb, f"Expected {sample} to be classified as forbidden, but was marked safe."


def test_authorized_roots_manager_lifecycle(tmp_path):
    """Verifies loading, granting, and persisting user-authorized roots."""
    store_file = tmp_path / "roots.json"
    mgr = AuthorizedRootsManager(store_file=store_file)

    # Valid user folder
    valid_folder = tmp_path / "MyProjects"
    valid_folder.mkdir()

    # Grant root
    ok, msg = mgr.grant_root(valid_folder)
    assert ok
    assert "Successfully authorized root" in msg

    # Re-load from storage
    loaded = mgr.load_roots()
    assert valid_folder in loaded

    # Attempting to grant a forbidden Windows path must fail
    ok_bad, msg_bad = mgr.grant_root(r"C:\Windows")
    assert not ok_bad
    assert "Access denied" in msg_bad


def test_filesystem_capability_open_file_and_folder(tmp_path):
    """Verifies open_file and open_folder execution and validation."""
    sandbox_dir = tmp_path / "sandbox"
    sandbox_dir.mkdir()

    test_file = sandbox_dir / "notes.txt"
    test_file.write_text("Hello PCA", encoding="utf-8")

    sub_dir = sandbox_dir / "subfolder"
    sub_dir.mkdir()

    cap = FilesystemCapability(allowed_roots=[sandbox_dir])

    # Mock os.startfile so tests run without launching external GUI windows
    with patch("os.startfile") as mock_startfile:
        # 1. Open File
        res_file = cap.open_file("notes.txt")
        assert res_file["status"] == "COMPLETED"
        assert res_file["verified"]
        assert mock_startfile.called

        # 2. Open File on a directory should fail
        res_file_err = cap.open_file("subfolder")
        assert not res_file_err["verified"]
        assert res_file_err["status"] == FilesystemErrorCode.INVALID_PATH.value

        # 3. Open Folder
        mock_startfile.reset_mock()
        res_dir = cap.open_folder("subfolder")
        assert res_dir["status"] == "COMPLETED"
        assert res_dir["verified"]
        assert mock_startfile.called

        # 4. Open outside sandbox returns structured security rejection
        res_sec = cap.open_file(r"C:\Windows\win.ini")
        assert not res_sec["verified"]
        assert res_sec["status"] == FilesystemErrorCode.PATH_OUTSIDE_SANDBOX.value

        # Direct path validation raises security exception
        with pytest.raises(FilesystemSecurityError):
            cap._validate_path(r"C:\Windows\win.ini")
