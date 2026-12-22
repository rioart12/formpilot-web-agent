"""
PCA Production Configuration Module.

Handles hierarchical configuration loading (defaults -> JSON config file -> environment variables).
All filesystem and storage paths resolve dynamically relative to a configurable base root
(PCA_HOME or repository root), preventing any machine-specific hardcoded paths.
"""

from dataclasses import dataclass, field
import json
import logging
import os
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

logger = logging.getLogger("PCA.Config")


def get_bundle_root() -> Path:
    """Returns the bundle root where static assets and default configs reside."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS).resolve()
    return Path(__file__).resolve().parent.parent


def get_base_root() -> Path:
    """Returns the base application directory root for data, logs, and sandbox."""
    env_root = os.environ.get("PCA_HOME")
    if env_root:
        return Path(env_root).resolve()
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    # Default to current working directory or repository root
    return Path(__file__).resolve().parent.parent



@dataclass
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: List[str] = field(default_factory=lambda: ["*"])


@dataclass
class RuntimeConfig:
    demo_mode: bool = True
    log_level: str = "INFO"


@dataclass
class LanguageConfig:
    mode: str = "hybrid"  # "deterministic" | "llm" | "hybrid"
    fast_path_enabled: bool = True


@dataclass
class LLMRuntimeConfig:
    enabled: bool = True
    base_model: str = "Qwen/Qwen3-4B-Instruct-2507"
    adapter_path: Path = field(default_factory=lambda: get_base_root() / "models" / "pca_semantic_model" / "adapter")
    device: str = "auto"
    timeout_seconds: float = 30.0
    max_new_tokens: int = 512
    temperature: float = 0.0


@dataclass
class SecurityConfig:
    filesystem_sandbox_root: Path = field(default_factory=lambda: get_base_root() / "workspace" / "sandbox")
    terminal_working_root: Path = field(default_factory=lambda: get_base_root() / "workspace")
    download_directory: Path = field(default_factory=lambda: get_base_root() / "workspace" / "downloads")
    browser_network_allow_private: bool = False


@dataclass
class StorageConfig:
    data_dir: Path = field(default_factory=lambda: get_base_root() / "data")
    user_model_path: Path = field(default_factory=lambda: get_base_root() / "data" / "user_model.json")
    experience_path: Path = field(default_factory=lambda: get_base_root() / "data" / "experience.json")
    permissions_path: Path = field(default_factory=lambda: get_base_root() / "data" / "permissions.json")


@dataclass
class VoiceConfig:
    enabled: bool = True
    stt_enabled: bool = True
    stt_provider: str = "whisper"
    stt_model: str = "base"
    stt_device: str = "cpu"
    stt_compute_type: str = "int8"
    stt_language: str = "id"
    stt_initial_prompt: str = "Buka Notepad, buka Chrome, buka kalkulator, cari berita di Google, buat folder, jalankan terminal."
    tts_enabled: bool = True
    tts_provider: str = "windows_sapi"
    tts_rate: int = 0
    tts_volume: int = 100
    push_to_talk: bool = True
    max_recording_seconds: float = 30.0


@dataclass
class PCAConfig:
    app_name: str = "Personal Cognitive Agent"
    version: str = "1.0.0"
    base_root: Path = field(default_factory=get_base_root)
    server: ServerConfig = field(default_factory=ServerConfig)
    runtime: RuntimeConfig = field(default_factory=RuntimeConfig)
    language: LanguageConfig = field(default_factory=LanguageConfig)
    llm: LLMRuntimeConfig = field(default_factory=LLMRuntimeConfig)
    security: SecurityConfig = field(default_factory=SecurityConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)

    def ensure_directories(self) -> None:
        """Creates required runtime directories safely."""
        self.security.filesystem_sandbox_root.mkdir(parents=True, exist_ok=True)
        self.security.terminal_working_root.mkdir(parents=True, exist_ok=True)
        self.security.download_directory.mkdir(parents=True, exist_ok=True)
        self.storage.data_dir.mkdir(parents=True, exist_ok=True)


_CACHED_CONFIG: Optional[PCAConfig] = None


def load_config(config_path: Optional[str] = None) -> PCAConfig:
    """
    Loads configuration from default JSON file and merges environment variables.
    """
    base_root = get_base_root()
    bundle_root = get_bundle_root()
    user_json = base_root / "config" / "default_config.json"
    bundled_json = bundle_root / "config" / "default_config.json"

    if config_path:
        target_path = Path(config_path)
    elif user_json.exists():
        target_path = user_json
    elif bundled_json.exists():
        target_path = bundled_json
    else:
        target_path = user_json

    cfg_dict: Dict[str, Any] = {}
    if target_path.exists():
        try:
            with open(target_path, "r", encoding="utf-8") as f:
                cfg_dict = json.load(f)
        except Exception as exc:
            logger.warning(f"Failed to parse config file at {target_path}: {exc}")

    # Build dataclasses with overrides from file and environment
    server_dict = cfg_dict.get("server", {})
    server_cfg = ServerConfig(
        host=os.environ.get("PCA_HOST", server_dict.get("host", "127.0.0.1")),
        port=int(os.environ.get("PCA_PORT", server_dict.get("port", 8000))),
        cors_origins=server_dict.get("cors_origins", ["*"]),
    )

    runtime_dict = cfg_dict.get("runtime", {})
    runtime_cfg = RuntimeConfig(
        demo_mode=os.environ.get("PCA_DEMO_MODE", str(runtime_dict.get("demo_mode", True))).lower() in ("true", "1", "yes"),
        log_level=os.environ.get("PCA_LOG_LEVEL", runtime_dict.get("log_level", "INFO")),
    )

    lang_dict = cfg_dict.get("language", {})
    lang_cfg = LanguageConfig(
        mode=os.environ.get("PCA_LANGUAGE_MODE", lang_dict.get("mode", "hybrid")).strip().lower(),
        fast_path_enabled=os.environ.get("PCA_FAST_PATH_ENABLED", str(lang_dict.get("fast_path_enabled", True))).lower() in ("true", "1", "yes"),
    )

    llm_dict = cfg_dict.get("llm", {})
    adapter_rel = os.environ.get("PCA_LLM_ADAPTER_PATH", llm_dict.get("adapter_path", "models/pca_semantic_model/adapter"))
    adapter_path = Path(adapter_rel) if Path(adapter_rel).is_absolute() else (base_root / adapter_rel)
    llm_cfg = LLMRuntimeConfig(
        enabled=os.environ.get("PCA_LLM_ENABLED", str(llm_dict.get("enabled", True))).lower() in ("true", "1", "yes"),
        base_model=os.environ.get("PCA_LLM_BASE_MODEL", llm_dict.get("base_model", "Qwen/Qwen3-4B-Instruct-2507")),
        adapter_path=adapter_path,
        device=os.environ.get("PCA_LLM_DEVICE", llm_dict.get("device", "auto")),
        timeout_seconds=float(os.environ.get("PCA_LLM_TIMEOUT", llm_dict.get("timeout_seconds", 30.0))),
        max_new_tokens=int(os.environ.get("PCA_LLM_MAX_NEW_TOKENS", llm_dict.get("max_new_tokens", 512))),
        temperature=float(os.environ.get("PCA_LLM_TEMPERATURE", llm_dict.get("temperature", 0.0))),
    )

    sec_dict = cfg_dict.get("security", {})
    fs_root_rel = os.environ.get("PCA_FILESYSTEM_ROOT", sec_dict.get("filesystem_sandbox_root", "workspace/sandbox"))
    fs_root = Path(fs_root_rel) if Path(fs_root_rel).is_absolute() else (base_root / fs_root_rel)
    term_root_rel = os.environ.get("PCA_TERMINAL_ROOT", sec_dict.get("terminal_working_root", "workspace"))
    term_root = Path(term_root_rel) if Path(term_root_rel).is_absolute() else (base_root / term_root_rel)
    dl_root_rel = os.environ.get("PCA_DOWNLOAD_DIR", sec_dict.get("download_directory", "workspace/downloads"))
    dl_root = Path(dl_root_rel) if Path(dl_root_rel).is_absolute() else (base_root / dl_root_rel)
    sec_cfg = SecurityConfig(
        filesystem_sandbox_root=fs_root,
        terminal_working_root=term_root,
        download_directory=dl_root,
        browser_network_allow_private=sec_dict.get("browser_network_allow_private", False),
    )

    storage_dict = cfg_dict.get("storage", {})
    data_dir_rel = os.environ.get("PCA_DATA_DIR", storage_dict.get("data_dir", "data"))
    data_dir = Path(data_dir_rel) if Path(data_dir_rel).is_absolute() else (base_root / data_dir_rel)
    storage_cfg = StorageConfig(
        data_dir=data_dir,
        user_model_path=data_dir / "user_model.json",
        experience_path=data_dir / "experience.json",
        permissions_path=data_dir / "permissions.json",
    )

    voice_dict = cfg_dict.get("voice", {})
    voice_cfg = VoiceConfig(
        enabled=os.environ.get("PCA_VOICE_ENABLED", str(voice_dict.get("enabled", True))).lower() in ("true", "1", "yes"),
        stt_enabled=os.environ.get("PCA_STT_ENABLED", str(voice_dict.get("stt_enabled", True))).lower() in ("true", "1", "yes"),
        stt_provider=os.environ.get("PCA_STT_PROVIDER", voice_dict.get("stt_provider", "whisper")),
        stt_model=os.environ.get("PCA_STT_MODEL", voice_dict.get("stt_model", "base")),
        stt_device=os.environ.get("PCA_STT_DEVICE", voice_dict.get("stt_device", "cpu")),
        stt_compute_type=os.environ.get("PCA_STT_COMPUTE_TYPE", voice_dict.get("stt_compute_type", "int8")),
        stt_language=os.environ.get("PCA_STT_LANGUAGE", voice_dict.get("stt_language", "id")),
        stt_initial_prompt=os.environ.get("PCA_STT_INITIAL_PROMPT", voice_dict.get("stt_initial_prompt", "Buka Notepad, buka Chrome, buka kalkulator, cari berita di Google, buat folder, jalankan terminal.")),
        tts_enabled=os.environ.get("PCA_TTS_ENABLED", str(voice_dict.get("tts_enabled", True))).lower() in ("true", "1", "yes"),
        tts_provider=os.environ.get("PCA_TTS_PROVIDER", voice_dict.get("tts_provider", "windows_sapi")),
        tts_rate=int(os.environ.get("PCA_TTS_RATE", voice_dict.get("tts_rate", 0))),
        tts_volume=int(os.environ.get("PCA_TTS_VOLUME", voice_dict.get("tts_volume", 100))),
        push_to_talk=os.environ.get("PCA_VOICE_PUSH_TO_TALK", str(voice_dict.get("push_to_talk", True))).lower() in ("true", "1", "yes"),
        max_recording_seconds=float(os.environ.get("PCA_VOICE_MAX_RECORDING_SECONDS", voice_dict.get("max_recording_seconds", 30.0))),
    )

    config = PCAConfig(
        app_name=cfg_dict.get("app_name", "Personal Cognitive Agent"),
        version=cfg_dict.get("version", "1.0.0"),
        base_root=base_root,
        server=server_cfg,
        runtime=runtime_cfg,
        language=lang_cfg,
        llm=llm_cfg,
        security=sec_cfg,
        storage=storage_cfg,
        voice=voice_cfg,
    )
    return config


def get_config(reload: bool = False) -> PCAConfig:
    """Returns the singleton application configuration."""
    global _CACHED_CONFIG
    if _CACHED_CONFIG is None or reload:
        _CACHED_CONFIG = load_config()
    return _CACHED_CONFIG
