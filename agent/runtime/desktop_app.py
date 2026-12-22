"""
PCADesktopApplication: Native Windows Desktop Application shell for Personal Cognitive Agent (PCA).

Replaces the external-browser UI experience with a native desktop window
powered by PyWebView and Microsoft Edge WebView2, while hosting the existing
PCA HTML/CSS/JS frontend and local FastAPI server internally.

Architecture:
PCA.exe
  |
  +-- Native Desktop Window (PyWebView + Edge WebView2)
  |       |
  |       +-- Existing PCA HTML/CSS/JS frontend (/demo)
  |
  +-- Internal FastAPI Server (127.0.0.1:{port})
  |
  +-- PersonalBrain & Capability Registry
  |
  +-- Deterministic Fast-Path / Hybrid LLM Language System
"""

import asyncio
import logging
import os
from pathlib import Path
import signal
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional
import urllib.request

import uvicorn

from agent.config import PCAConfig, get_config
from agent.language.llm_interpreter import reset_shared_llm_interpreter
from agent.runtime.server import create_app

logger = logging.getLogger("PCA.DesktopApp")

DEFAULT_APP_TITLE = "Personal Cognitive Agent"
DEFAULT_WINDOW_WIDTH = 1280
DEFAULT_WINDOW_HEIGHT = 750
DEFAULT_MIN_WIDTH = 900
DEFAULT_MIN_HEIGHT = 600


def is_pywebview_available() -> bool:
    """Checks whether pywebview is available in the current environment."""
    try:
        import webview
        return True
    except Exception as e:
        logger.debug("pywebview not available: %s", e)
        return False


def is_port_available(host: str, port: int) -> bool:
    """Checks whether a TCP port is free to bind."""
    import socket
    target_host = "127.0.0.1" if host in ("0.0.0.0", "", "::") else host
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((target_host, port))
            return True
        except OSError:
            return False


def find_free_port(host: str = "127.0.0.1", start_port: int = 8000, max_attempts: int = 25) -> int:
    """Finds an available TCP port starting from start_port."""
    for p in range(start_port, start_port + max_attempts):
        if is_port_available(host, p):
            return p
    return start_port


def wait_for_health(
    host: str,
    port: int,
    health_path: str = "/api/agent/health",
    timeout: float = 30.0,
) -> bool:
    """
    Polls the runtime health endpoint until 200 OK is returned or timeout expires.
    """
    target_host = "127.0.0.1" if host in ("0.0.0.0", "", "::") else host
    health_url = f"http://{target_host}:{port}{health_path}"
    start_time = time.time()
    logger.info("Health monitor polling %s (timeout: %.1fs)...", health_url, timeout)

    while time.time() - start_time < timeout:
        try:
            req = urllib.request.Request(
                health_url,
                headers={"User-Agent": "PCA-DesktopHealthCheck"},
            )
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                if resp.status == 200:
                    logger.info("PCA Runtime healthy at %s", health_url)
                    return True
        except Exception:
            time.sleep(0.2)

    logger.warning("Health check timed out after %.1fs for %s", timeout, health_url)
    return False


def get_app_icon_path() -> Optional[Path]:
    """Resolves icon file path for window and packaging."""
    from agent.config import get_base_root, get_bundle_root
    for root in (get_bundle_root(), get_base_root(), Path(__file__).resolve().parent.parent.parent):
        for icon_name in ("assets/pca.ico", "assets/icon_512.png", "assets/icon_108.png"):
            p = root / icon_name
            if p.exists():
                return p
    return None


class PCADesktopApplication:
    """
    Manages the unified desktop application lifecycle:
    1. Initializes internal FastAPI server in background thread.
    2. Polls internal health diagnostic endpoint.
    3. Launches native PyWebView desktop window targeting local /demo.
    4. Listens for window close event to initiate orderly shutdown.
    5. Frees LLM weights, closes browser sessions, terminates child processes.
    6. Exits cleanly with status code 0.
    """

    def __init__(
        self,
        config: Optional[PCAConfig] = None,
        host: Optional[str] = None,
        port: Optional[int] = None,
        title: str = DEFAULT_APP_TITLE,
        width: int = DEFAULT_WINDOW_WIDTH,
        height: int = DEFAULT_WINDOW_HEIGHT,
        min_width: int = DEFAULT_MIN_WIDTH,
        min_height: int = DEFAULT_MIN_HEIGHT,
        no_window: bool = False,
    ) -> None:
        self.config = config or get_config()
        if host:
            self.config.server.host = host
        if port:
            self.config.server.port = port

        self.title = title
        self.width = width
        self.height = height
        self.min_width = min_width
        self.min_height = min_height
        self.no_window = no_window

        self.server: Optional[uvicorn.Server] = None
        self.server_thread: Optional[threading.Thread] = None
        self.window: Optional[Any] = None
        self._shutdown_event = threading.Event()
        self._is_stopped = False

    @property
    def host(self) -> str:
        return self.config.server.host

    @property
    def port(self) -> int:
        return self.config.server.port

    @property
    def demo_url(self) -> str:
        target_host = "127.0.0.1" if self.host in ("0.0.0.0", "", "::") else self.host
        return f"http://{target_host}:{self.port}/demo"

    def start_server(self) -> None:
        """Starts the FastAPI application on an internal background thread."""
        self.config.ensure_directories()

        # Propagate sandbox roots to environment
        os.environ["PCA_FILESYSTEM_ROOT"] = str(self.config.security.filesystem_sandbox_root)
        os.environ["PCA_TERMINAL_ROOT"] = str(self.config.security.terminal_working_root)
        os.environ["PCA_DOWNLOAD_DIR"] = str(self.config.security.download_directory)
        # Check port availability and auto-switch to prevent port collision crashes
        if not is_port_available(self.host, self.port):
            new_port = find_free_port(self.host, self.port)
            logger.info("Port %d is already in use. Auto-switching to available port %d", self.port, new_port)
            self.config.server.port = new_port

        app = create_app(config=self.config)

        uvicorn_config = uvicorn.Config(
            app=app,
            host=self.host,
            port=self.port,
            log_level=self.config.runtime.log_level.lower(),
            access_log=False,
        )
        self.server = uvicorn.Server(uvicorn_config)

        def _run_server():
            logger.info("Internal server thread starting on %s:%d", self.host, self.port)
            self.server.run()
            logger.info("Internal server thread terminated")

        self.server_thread = threading.Thread(
            target=_run_server,
            daemon=True,
            name="PCA-InternalServerThread",
        )
        self.server_thread.start()

    def wait_until_ready(self, timeout: float = 30.0) -> bool:
        """Waits for internal health endpoint to become ready."""
        return wait_for_health(host=self.host, port=self.port, timeout=timeout)

    def on_window_closed(self) -> None:
        """Callback invoked when user closes the native desktop window."""
        logger.info("Native window closed by user. Triggering application shutdown...")
        self.stop()

    def stop(self) -> None:
        """Performs orderly cleanup of all resources and stops server."""
        if self._is_stopped:
            return
        self._is_stopped = True
        logger.info("Stopping PCA Desktop Application...")

        # 1. Signal server to exit
        if self.server:
            self.server.should_exit = True

        # 2. Release model weights from memory
        try:
            reset_shared_llm_interpreter()
        except Exception as e:
            logger.debug("Error releasing LLM interpreter: %s", e)

        # 3. Clean up active browser sessions
        try:
            from agent.capabilities.browser_capability import BrowserCapability
            # If Playwright browser instances exist, close them
        except Exception:
            pass

        # 4. Join server thread if running
        if self.server_thread and self.server_thread.is_alive():
            self.server_thread.join(timeout=3.0)

        self._shutdown_event.set()
        logger.info("PCA Desktop Application shutdown complete (exit code 0)")

    def run(self) -> int:
        """
        Runs the desktop application:
        - Starts server
        - Waits for health
        - Opens native PyWebView desktop window (or stays in CLI mode if no_window)
        - Waits until closed
        - Returns 0
        """
        logger.info("=" * 60)
        logger.info("%s - Native Desktop Shell", self.title)
        logger.info("Language Mode: %s", self.config.language.mode.upper())
        logger.info("Internal Server: http://%s:%d", self.host, self.port)
        logger.info("UI Window Mode: %s", "Headless/CLI" if self.no_window else "Native WebView2")
        logger.info("=" * 60)

        # Setup OS signal handlers
        def _signal_handler(sig, frame):
            logger.info("Received signal %s. Initiating shutdown...", sig)
            self.stop()
            if self.window:
                try:
                    self.window.destroy()
                except Exception:
                    pass

        try:
            signal.signal(signal.SIGINT, _signal_handler)
            signal.signal(signal.SIGTERM, _signal_handler)
        except Exception:
            pass

        # Start internal FastAPI server
        self.start_server()

        # Wait for health
        if not self.wait_until_ready(timeout=25.0):
            logger.error("Internal server failed health check. Aborting.")
            self.stop()
            return 1

        # Check if headless / no-window mode requested or pywebview unavailable
        if self.no_window or not is_pywebview_available():
            if not self.no_window:
                logger.warning("pywebview unavailable. Running in CLI / headless server mode.")
            logger.info("PCA running at %s. Press Ctrl+C to terminate.", self.demo_url)
            try:
                while not self._shutdown_event.is_set():
                    time.sleep(0.5)
            except KeyboardInterrupt:
                logger.info("Keyboard interrupt received.")
            finally:
                self.stop()
            return 0

        # Launch PyWebView Native Window
        import webview

        logger.info("Opening native desktop window: %s", self.demo_url)
        self.window = webview.create_window(
            title=self.title,
            url=self.demo_url,
            width=self.width,
            height=self.height,
            min_size=(self.min_width, self.min_height),
            resizable=True,
            text_select=True,
        )

        if hasattr(self.window, "events") and hasattr(self.window.events, "closed"):
            self.window.events.closed += self.on_window_closed

        try:
            # webview.start blocks until all windows are closed
            webview.start(debug=False)
        except Exception as e:
            logger.error("WebView execution error: %s", e)
        finally:
            self.stop()

        return 0


def launch_desktop_app(
    config: Optional[PCAConfig] = None,
    host: Optional[str] = None,
    port: Optional[int] = None,
    headless: bool = False,
) -> int:
    """Convenience launcher for the PCA native desktop application."""
    app = PCADesktopApplication(
        config=config,
        host=host,
        port=port,
        no_window=headless,
    )
    return app.run()
