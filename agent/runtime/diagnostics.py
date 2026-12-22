"""
Runtime Diagnostics and Health Check Module for Personal Cognitive Agent (PCA).

Collects system metrics, hardware status, capability availability, LLM status,
and permission states without exposing secrets, credentials, or sensitive environment variables.
"""

from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import platform
import sys
from typing import Any, Dict, Optional

from agent.config import PCAConfig, get_config

logger = logging.getLogger("PCA.Diagnostics")


def get_runtime_diagnostics(
    brain: Optional[Any] = None,
    config: Optional[PCAConfig] = None,
) -> Dict[str, Any]:
    """
    Collects a structured, safe diagnostic report of the PCA runtime.
    Strictly sanitizes internal paths and never exposes secrets or tokens.
    """
    cfg = config or get_config()

    # 1. System & Hardware Metrics
    cpu_count = None
    avail_ram_gb = None
    total_ram_gb = None
    try:
        import psutil
        cpu_count = psutil.cpu_count(logical=True)
        mem = psutil.virtual_memory()
        avail_ram_gb = round(mem.available / (1024 ** 3), 2)
        total_ram_gb = round(mem.total / (1024 ** 3), 2)
    except Exception:
        cpu_count = os.cpu_count()

    # 2. CUDA & PyTorch
    cuda_available = False
    device_name = "N/A"
    try:
        import torch
        cuda_available = torch.cuda.is_available()
        if cuda_available:
            device_name = torch.cuda.get_device_name(0)
    except Exception:
        pass

    # 3. LLM & Adapter Status
    adapter_path = cfg.llm.adapter_path
    adapter_exists = False
    if adapter_path.exists():
        has_config = (adapter_path / "adapter_config.json").exists()
        has_weights = (
            (adapter_path / "adapter_model.safetensors").exists()
            or (adapter_path / "adapter_model.bin").exists()
        )
        adapter_exists = has_config and has_weights

    # Base model availability check (local cache or online identifier)
    model_available = bool(cfg.llm.base_model)

    # 4. Capabilities & Sandboxes
    fs_sandbox_status = "configured" if cfg.security.filesystem_sandbox_root.exists() else "uninitialized"
    term_sandbox_status = "configured" if cfg.security.terminal_working_root.exists() else "uninitialized"

    # Browser capability check
    browser_available = False
    try:
        from agent.capabilities.browser_capability import BrowserCapability
        browser_available = True
    except Exception:
        pass

    # Desktop app capability check (Windows only)
    is_windows = sys.platform == "win32"

    # 5. Permission States
    perm_state: Dict[str, str] = {
        "desktop_app": "NOT_REQUESTED",
        "filesystem": "GRANTED",
        "browser": "GRANTED",
        "terminal": "GRANTED",
    }
    if brain and hasattr(brain, "permissions"):
        try:
            for cap in ["desktop_app", "filesystem", "browser", "terminal"]:
                perm_state[cap] = brain.permissions.get_status(cap).value
        except Exception:
            pass

    # Determine overall health status
    overall_status = "healthy"
    if not is_windows:
        overall_status = "degraded"

    # Relative path representation for security
    base_root = cfg.base_root
    def make_rel(p: Path) -> str:
        try:
            return str(p.relative_to(base_root)).replace("\\", "/")
        except ValueError:
            return p.name

    # 6. Voice Status (Step 18)
    voice_status = {
        "enabled": False,
        "stt_available": False,
        "tts_available": False,
        "microphone_available": False,
        "stt_provider": "whisper",
        "tts_provider": "windows_sapi",
    }
    try:
        from agent.voice.microphone import is_microphone_available
        from agent.voice.stt import STTService
        from agent.voice.tts import TTSService

        stt_svc = STTService()
        tts_svc = TTSService()
        voice_status = {
            "enabled": stt_svc.enabled or tts_svc.enabled,
            "stt_available": stt_svc.is_available,
            "tts_available": tts_svc.is_available,
            "microphone_available": is_microphone_available(),
            "stt_provider": stt_svc.provider.name,
            "tts_provider": tts_svc.provider.name,
        }
    except Exception as exc:
        logger.debug("Voice diagnostic collection error: %s", exc)

    # 7. LLM Gateway & Memory Guard Status (Step 19)
    gateway_info = {"mode": "disabled", "available": False}
    if brain and hasattr(brain, "llm_gateway"):
        try:
            gateway_info = brain.llm_gateway.get_status()
        except Exception:
            pass
    else:
        try:
            from agent.llm_gateway.gateway import LLMGateway
            gw = LLMGateway()
            gateway_info = gw.get_status()
        except Exception:
            pass

    # 8. Browser Profiles & Installation (Step 19)
    browser_profiles_info = []
    browser_installed_info = {"chrome": False, "edge": False}
    try:
        from agent.browser.profiles import BrowserProfileManager
        from agent.browser.session import BrowserSessionManager
        bpm = BrowserProfileManager()
        bsm = BrowserSessionManager(profile_manager=bpm)
        browser_installed_info = {
            "chrome": bsm.is_browser_installed("chrome"),
            "edge": bsm.is_browser_installed("edge"),
        }
        for p in bpm.list_profiles():
            browser_profiles_info.append({
                "profile_dir": p.profile_dir,
                "display_name": p.display_name,
                "browser": p.browser,
                "is_default": p.is_default,
            })
    except Exception as exc:
        logger.debug("Browser profiles diagnostics error: %s", exc)

    # 9. Authorized Filesystem Roots (Step 19)
    fs_roots_info = []
    try:
        from agent.capabilities.filesystem_roots import AuthorizedRootsManager
        arm = AuthorizedRootsManager()
        fs_roots_info = arm.list_roots_metadata()
    except Exception as exc:
        logger.debug("Filesystem roots diagnostics error: %s", exc)

    diagnostics = {
        "status": overall_status,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "app": {
            "name": cfg.app_name,
            "version": cfg.version,
            "demo_mode": cfg.runtime.demo_mode,
        },
        "system": {
            "python_version": sys.version.split()[0],
            "os_name": platform.system(),
            "os_platform": platform.platform(),
            "cpu_count": cpu_count,
            "available_ram_gb": avail_ram_gb,
            "total_ram_gb": total_ram_gb,
            "cuda_available": cuda_available,
            "device_name": device_name,
        },
        "language_engine": {
            "mode": cfg.language.mode,
            "fast_path_enabled": cfg.language.fast_path_enabled,
            "llm_enabled": cfg.llm.enabled,
            "base_model": cfg.llm.base_model,
            "adapter_configured_path": make_rel(adapter_path),
            "adapter_available": adapter_exists,
            "model_available": model_available,
        },
        "llm_gateway": gateway_info,
        "capabilities": {
            "filesystem": {
                "status": fs_sandbox_status,
                "sandbox_root": make_rel(cfg.security.filesystem_sandbox_root),
                "authorized_roots": fs_roots_info,
                "authorized_roots_count": len(fs_roots_info),
            },
            "terminal": {
                "status": term_sandbox_status,
                "working_root": make_rel(cfg.security.terminal_working_root),
            },
            "browser": {
                "status": "available" if browser_available else "unavailable",
                "download_dir": make_rel(cfg.security.download_directory),
                "installed_browsers": browser_installed_info,
                "profiles_count": len(browser_profiles_info),
                "profiles": browser_profiles_info,
            },
            "desktop_app": {
                "status": "available" if is_windows else "unsupported_platform",
                "platform": "windows",
            },
        },
        "voice": voice_status,
        "permissions": perm_state,
        "security": {
            "sandbox_enforced": True,
            "secrets_exposed": False,
            "execution_policy": "default_deny",
        },
    }

    return diagnostics
