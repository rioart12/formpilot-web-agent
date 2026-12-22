"""
Production Entrypoint for Personal Cognitive Agent (PCA).

Launches the unified PCA desktop application:
- Native Desktop Window (PyWebView with Microsoft Edge WebView2)
- Internal FastAPI REST API & Health Diagnostics (127.0.0.1:{port})
- WebSocket Event Stream
- Demo Mode Interface
- Capability Registry & PersonalBrain
- Deterministic Fast-Path / Hybrid LLM Language System

Supports graceful shutdown:
- Unloads LLM weights and frees memory
- Closes any active browser instances
- Cleans up child processes and temporary resources
- Exits cleanly with code 0
"""

import argparse
import logging
import os
from pathlib import Path
import sys

from agent.config import get_config, load_config
from agent.runtime.desktop_app import PCADesktopApplication

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("PCA.Entrypoint")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Personal Cognitive Agent (PCA) Native Desktop Application")
    parser.add_argument("--host", type=str, default=None, help="Host address to bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=None, help="Port to bind (default: 8000)")
    parser.add_argument("--mode", type=str, default=None, choices=["deterministic", "llm", "hybrid"], help="Language interpreter mode")
    parser.add_argument("--config", type=str, default=None, help="Path to custom JSON configuration file")
    parser.add_argument("--demo", action="store_true", help="Explicitly enable demo mode")
    parser.add_argument("--no-browser", action="store_true", help="Do not open any external browser")
    parser.add_argument(
        "--no-window",
        "--cli",
        "--headless",
        action="store_true",
        dest="no_window",
        help="Run without opening native desktop window (headless / CLI mode)",
    )
    args = parser.parse_args()

    # Load configuration
    cfg = load_config(args.config) if args.config else get_config()

    if args.host:
        cfg.server.host = args.host
    if args.port:
        cfg.server.port = args.port
    if args.mode:
        cfg.language.mode = args.mode
    if args.demo:
        cfg.runtime.demo_mode = True

    # Ensure all sandbox, workspace, and data directories exist
    cfg.ensure_directories()

    # Propagate sandbox roots to environment variables
    os.environ["PCA_FILESYSTEM_ROOT"] = str(cfg.security.filesystem_sandbox_root)
    os.environ["PCA_TERMINAL_ROOT"] = str(cfg.security.terminal_working_root)
    os.environ["PCA_DOWNLOAD_DIR"] = str(cfg.security.download_directory)
    os.environ["PCA_DATA_DIR"] = str(cfg.storage.data_dir)

    desktop_app = PCADesktopApplication(
        config=cfg,
        host=cfg.server.host,
        port=cfg.server.port,
        no_window=args.no_window,
    )

    exit_code = desktop_app.run()
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
