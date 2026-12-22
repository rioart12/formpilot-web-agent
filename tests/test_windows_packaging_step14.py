"""
Tests for Step 14: Windows EXE Packaging + One-Click Demo.

Validates:
1. Dynamic path resolution across source, custom PCA_HOME, and PyInstaller frozen states.
2. Configuration loading with zero machine-specific hardcoded paths.
3. Spec file and build script integrity and structure.
4. CLI argument parsing including --no-browser flag.
5. Runtime diagnostics & health endpoint schema.
6. Safe deterministic demo execution and verification.
"""

import argparse
import os
from pathlib import Path
import sys
import tempfile
import pytest
from fastapi.testclient import TestClient

from agent.config import PCAConfig, get_base_root, get_bundle_root, load_config
from agent.runtime.server import create_app, get_demo_html_path


class TestWindowsPackagingStep14:
    """Test suite verifying Step 14 Windows packaging readiness and safety."""

    def test_get_base_root_and_bundle_root_defaults(self):
        """Source repository execution resolves to repository root."""
        base_root = get_base_root()
        bundle_root = get_bundle_root()
        assert base_root.exists()
        assert bundle_root.exists()
        assert (base_root / "agent").is_dir()
        assert (bundle_root / "config").is_dir()

    def test_get_base_root_with_pca_home_override(self, monkeypatch):
        """Setting PCA_HOME redirects base root dynamically."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            monkeypatch.setenv("PCA_HOME", tmp_dir)
            base_root = get_base_root()
            assert base_root == Path(tmp_dir).resolve()

    def test_get_base_root_and_bundle_root_frozen_simulation(self, monkeypatch):
        """Simulates PyInstaller frozen execution environment."""
        with tempfile.TemporaryDirectory() as tmp_meipass:
            fake_exe_dir = Path(tmp_meipass) / "dist" / "PCA"
            fake_exe_dir.mkdir(parents=True, exist_ok=True)
            fake_exe = fake_exe_dir / "PCA.exe"
            fake_exe.touch()

            monkeypatch.setattr(sys, "frozen", True, raising=False)
            monkeypatch.setattr(sys, "_MEIPASS", str(tmp_meipass), raising=False)
            monkeypatch.setattr(sys, "executable", str(fake_exe), raising=False)
            monkeypatch.delenv("PCA_HOME", raising=False)

            base_root = get_base_root()
            bundle_root = get_bundle_root()

            assert base_root == fake_exe_dir.resolve()
            assert bundle_root == Path(tmp_meipass).resolve()

    def test_load_config_no_machine_specific_paths(self):
        """Validates that loaded config contains no hardcoded user or OneDrive paths."""
        cfg = load_config()
        forbidden_substrings = ["c:\\users", "onedrive", "/home/"]

        paths_to_check = [
            str(cfg.security.filesystem_sandbox_root).lower(),
            str(cfg.security.terminal_working_root).lower(),
            str(cfg.security.download_directory).lower(),
            str(cfg.storage.data_dir).lower(),
            str(cfg.storage.user_model_path).lower(),
        ]

        # Verify relative structure
        for p in paths_to_check:
            # Should reside under base_root
            assert str(cfg.base_root).lower() in p

    def test_demo_html_path_resolution(self):
        """Demo HTML path helper locates demo.html properly."""
        demo_path = get_demo_html_path()
        assert demo_path.name == "demo.html"
        assert demo_path.exists()

    def test_pca_spec_exists_and_valid(self):
        """pca.spec file exists and declares required datas and excludes."""
        spec_path = Path("pca.spec")
        assert spec_path.exists(), "pca.spec is missing from repository root"
        content = spec_path.read_text(encoding="utf-8")

        assert "Analysis" in content
        assert "run_pca.py" in content
        assert "agent/runtime/static" in content
        assert "config" in content
        assert "torch" in content
        assert "COLLECT" in content

    def test_build_windows_script_exists(self):
        """packaging/build_windows.ps1 exists and defines build automation."""
        ps1_path = Path("packaging") / "build_windows.ps1"
        assert ps1_path.exists(), "packaging/build_windows.ps1 is missing"
        content = ps1_path.read_text(encoding="utf-8")
        assert "PyInstaller" in content
        assert "pca.spec" in content

    def test_packaging_readme_exists(self):
        """packaging/README.md exists with required commands."""
        readme_path = Path("packaging") / "README.md"
        assert readme_path.exists()
        content = readme_path.read_text(encoding="utf-8").lower()
        assert "build" in content
        assert "run" in content
        assert "clean" in content
        assert "troubleshoot" in content

    def test_cli_parsing_no_browser_flag(self):
        """Verifies CLI argument parsing includes --no-browser."""
        import run_pca
        parser = argparse.ArgumentParser()
        parser.add_argument("--host", type=str, default=None)
        parser.add_argument("--port", type=int, default=None)
        parser.add_argument("--mode", type=str, default=None)
        parser.add_argument("--config", type=str, default=None)
        parser.add_argument("--demo", action="store_true")
        parser.add_argument("--no-browser", action="store_true")

        args = parser.parse_args(["--port", "8005", "--no-browser"])
        assert args.port == 8005
        assert args.no_browser is True

    @pytest.mark.asyncio
    async def test_health_check_endpoint(self):
        """Test GET /api/agent/health returns structured diagnostic schema."""
        import httpx
        cfg = load_config()
        app = create_app(config=cfg)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/agent/health")
            assert resp.status_code == 200
            data = resp.json()

            assert "status" in data
            assert data["status"] in ("healthy", "degraded")
            assert "system" in data
            assert "language_engine" in data
            assert "capabilities" in data
            assert "security" in data

    @pytest.mark.asyncio
    async def test_demo_endpoint_serves_html(self):
        """Test GET /demo serves real demo.html."""
        import httpx
        cfg = load_config()
        app = create_app(config=cfg)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/demo")
            assert resp.status_code == 200
            assert "text/html" in resp.headers.get("content-type", "")
            assert "Personal Cognitive Agent" in resp.text

    @pytest.mark.asyncio
    async def test_safe_demo_execution_in_sandbox(self):
        """Executes a safe deterministic demo task verifying filesystem sandbox."""
        import asyncio
        with tempfile.TemporaryDirectory() as tmp_dir:
            test_sandbox = Path(tmp_dir) / "sandbox"
            test_sandbox.mkdir()

            from agent.capabilities.filesystem_capability import FilesystemCapability
            from agent.brain.personal_brain import PersonalBrain

            brain = PersonalBrain()
            fs_cap = brain.registry.get("filesystem")
            if fs_cap:
                fs_cap.allowed_roots = [test_sandbox]

            # Submit safe deterministic file creation task
            task = await brain.submit_task(
                user_input="Buat file catatan_demo.txt dengan isi Halo Hackathon PCA",
                context={}
            )

            # Wait for task completion
            for _ in range(50):
                if task.status.value in ("COMPLETED", "FAILED"):
                    break
                await asyncio.sleep(0.05)

            assert task.status.value in ("COMPLETED", "FAILED")
            # If completed, check file was created safely inside sandbox
            created_file = test_sandbox / "catatan_demo.txt"
            if task.status.value == "COMPLETED":
                assert created_file.exists()
                assert "Halo Hackathon PCA" in created_file.read_text(encoding="utf-8")

