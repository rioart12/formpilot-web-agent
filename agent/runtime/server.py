"""
FastAPI Server and Web Application for Personal Cognitive Agent (PCA).

Provides REST and WebSocket endpoints:
- GET  /                     -> Serves Demo UI
- GET  /demo                 -> Serves Demo UI
- GET  /api/agent/health     -> Deterministic runtime diagnostics (no secrets)
- POST /api/agent/task       -> Submits new natural language task
- GET  /api/agent/task/{id}  -> Returns live task execution state
- POST /api/agent/task/{id}/clarify -> Submits user clarification choice
- POST /api/agent/task/{id}/confirm -> Submits destructive confirmation
- WS   /ws/agent             -> Real-time event streaming via EventBus
"""

from contextlib import asynccontextmanager
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agent.brain.models import AgentTask, TaskStatus
from agent.brain.personal_brain import PersonalBrain
from agent.config import PCAConfig, get_config
from agent.language.llm_interpreter import reset_shared_llm_interpreter
from agent.runtime.diagnostics import get_runtime_diagnostics

logger = logging.getLogger("PCA.Server")

def get_demo_html_path() -> Path:
    """Resolves demo.html path across source tree and packaged bundle."""
    try:
        from agent.config import get_bundle_root
        bundled = get_bundle_root() / "agent" / "runtime" / "static" / "demo.html"
        if bundled.exists():
            return bundled
    except Exception:
        pass
    local_path = Path(__file__).resolve().parent / "static" / "demo.html"
    if local_path.exists():
        return local_path
    try:
        from agent.config import get_base_root
        base_static = get_base_root() / "agent" / "runtime" / "static" / "demo.html"
        if base_static.exists():
            return base_static
    except Exception:
        pass
    return local_path


STATIC_DIR = Path(__file__).resolve().parent / "static"
DEMO_HTML = get_demo_html_path()


class TaskSubmitRequest(BaseModel):
    input: str
    context: Dict[str, Any] = Field(default_factory=dict)


class ClarifyRequest(BaseModel):
    choice: str


class ConfirmRequest(BaseModel):
    confirmed: bool = True


class VoiceCommandRequest(BaseModel):
    text: Optional[str] = None
    language: Optional[str] = "id"
    context: Dict[str, Any] = Field(default_factory=dict)


class VoiceSpeakRequest(BaseModel):
    text: str


class GrantRootRequest(BaseModel):
    path: str


class MemoryConfirmRequest(BaseModel):
    id: str
    type: str = "knowledge"  # "knowledge" or "experience"


class FileActionRequest(BaseModel):
    path: str


class ConnectionManager:
    """Manages active WebSocket connections for live event streaming."""

    def __init__(self) -> None:
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: Dict[str, Any]) -> None:
        disconnected = []
        for conn in self.active_connections:
            try:
                await conn.send_json(message)
            except Exception:
                disconnected.append(conn)
        for conn in disconnected:
            self.disconnect(conn)


ws_manager = ConnectionManager()


def create_app(
    brain: Optional[PersonalBrain] = None,
    config: Optional[PCAConfig] = None,
) -> FastAPI:
    """Factory creating and configuring the FastAPI application."""
    cfg = config or get_config()
    cfg.ensure_directories()

    # Propagate sandbox roots to environment so Capabilities are properly initialized
    os.environ["PCA_FILESYSTEM_ROOT"] = str(cfg.security.filesystem_sandbox_root)
    os.environ["PCA_TERMINAL_ROOT"] = str(cfg.security.terminal_working_root)
    os.environ["PCA_DOWNLOAD_DIR"] = str(cfg.security.download_directory)
    os.environ["PCA_DATA_DIR"] = str(cfg.storage.data_dir)

    agent_brain = brain or PersonalBrain()
    fs_cap = agent_brain.registry.get("filesystem")
    if fs_cap and not getattr(fs_cap, "allowed_roots", None):
        from agent.brain.models import CapabilityStatus
        fs_cap.allowed_roots = [cfg.security.filesystem_sandbox_root]
        fs_cap._status = CapabilityStatus.AVAILABLE

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Startup
        logger.info(f"Starting {cfg.app_name} v{cfg.version} (Demo mode: {cfg.runtime.demo_mode})")

        # Forward BrainEvent bus to WebSocket manager
        async def on_brain_event(event):
            try:
                await ws_manager.broadcast({
                    "task_id": event.task_id,
                    "type": event.type.value if hasattr(event.type, "value") else str(event.type),
                    "data": event.data,
                    "timestamp": event.timestamp,
                })
            except Exception:
                pass

        if hasattr(agent_brain.event_bus, "subscribe_all"):
            agent_brain.event_bus.subscribe_all(on_brain_event)

        yield

        # Shutdown
        logger.info("Shutting down PCA runtime...")
        # 1. Unload LLM model from memory
        reset_shared_llm_interpreter()
        # 2. Cleanup browser resources if initialized
        browser_cap = agent_brain.registry.get("browser")
        if browser_cap and hasattr(browser_cap, "close"):
            try:
                await browser_cap.close()
            except Exception as e:
                logger.warning(f"Error closing browser during shutdown: {e}")
        # 3. Cleanup voice resources if active
        try:
            if hasattr(app.state, "voice"):
                app.state.voice.stop()
        except Exception as e:
            logger.debug(f"Error stopping voice during shutdown: {e}")
        logger.info("PCA shutdown complete.")

    app = FastAPI(
        title=cfg.app_name,
        version=cfg.version,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.server.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Attach shared instances to app state
    app.state.brain = agent_brain
    app.state.config = cfg

    from agent.voice.voice_service import VoiceService
    app.state.voice = VoiceService(brain=agent_brain)

    # --------------------------------------------------------------------------
    # Frontend Demo UI Routes
    # --------------------------------------------------------------------------

    # Mount static assets directory if available
    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", response_class=FileResponse)
    async def serve_index():
        demo_file = get_demo_html_path()
        if demo_file.exists():
            return FileResponse(demo_file)
        raise HTTPException(status_code=404, detail="Demo UI not found.")

    @app.get("/demo", response_class=FileResponse)
    async def serve_demo():
        demo_file = get_demo_html_path()
        if demo_file.exists():
            return FileResponse(demo_file)
        raise HTTPException(status_code=404, detail="Demo UI not found.")

    # --------------------------------------------------------------------------
    # Diagnostics & Health Check Route (Part A)
    # --------------------------------------------------------------------------

    @app.get("/api/agent/health")
    async def get_health():
        """Returns structured, sanitized runtime diagnostics."""
        diag = get_runtime_diagnostics(brain=app.state.brain, config=app.state.config)
        return JSONResponse(content=diag)

    # --------------------------------------------------------------------------
    # Task Submission & Execution Routes
    # --------------------------------------------------------------------------

    @app.post("/api/agent/task")
    async def submit_task(req: TaskSubmitRequest):
        """Submits a natural language task to PersonalBrain."""
        user_input = req.input.strip()
        if not user_input:
            raise HTTPException(status_code=400, detail="Task input cannot be empty.")

        task = await app.state.brain.submit_task(user_input=user_input, context=req.context)
        return {
            "task_id": task.task_id,
            "status": task.status.value,
            "user_input": task.user_input,
            "created_at": task.created_at,
        }

    @app.get("/api/agent/tasks")
    async def list_tasks(limit: int = 50):
        """Returns list of recent task execution records with progress and verification."""
        tasks = list(app.state.brain._tasks.values())
        tasks.sort(key=lambda t: getattr(t, "created_at", 0), reverse=True)
        results = []
        for task in tasks[:limit]:
            verified_count = 0
            total_steps = len(task.subgoals) if task.subgoals else 0
            if task.subgoals:
                from agent.brain.models import SubGoalStatus
                for sg in task.subgoals:
                    if getattr(sg, "status", None) == SubGoalStatus.COMPLETED:
                        verified_count += 1
            results.append({
                "task_id": task.task_id,
                "user_input": task.user_input,
                "status": task.status.value if hasattr(task.status, "value") else str(task.status),
                "created_at": task.created_at,
                "updated_at": task.updated_at,
                "duration_s": round(task.updated_at - task.created_at, 2) if (task.updated_at and task.created_at) else 0.0,
                "total_steps": total_steps,
                "verified_steps": verified_count,
                "error": task.error,
            })
        return {"tasks": results, "count": len(results)}

    @app.get("/api/agent/task/{task_id}")
    async def get_task_status(task_id: str):
        """Retrieves task state, status, subgoals, and verification."""
        task = app.state.brain.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail=f"Task {task_id} not found.")

        # Serialize subgoals and verification safely
        subgoals_data = []
        if task.subgoals:
            for sg in task.subgoals:
                subgoals_data.append({
                    "id": sg.id,
                    "description": sg.description,
                    "capability": sg.capability,
                    "action": sg.action,
                    "status": sg.status.value if hasattr(sg.status, "value") else str(sg.status),
                    "error": sg.error,
                })

        verification_data = None
        if task.verification:
            if isinstance(task.verification, dict):
                verification_data = {
                    "verified": task.verification.get("verified", False),
                    "status": task.verification.get("status", "UNVERIFIED"),
                    "message": task.verification.get("message", ""),
                }
            else:
                verification_data = {
                    "verified": getattr(task.verification, "verified", False),
                    "status": task.verification.status.value if hasattr(task.verification.status, "value") else str(task.verification.status),
                    "message": getattr(task.verification, "message", ""),
                }

        return {
            "task_id": task.task_id,
            "user_input": task.user_input,
            "status": task.status.value,
            "current_stage": task.current_stage.value if hasattr(task.current_stage, "value") else str(task.current_stage),
            "canonical_task": task.canonical_task,
            "subgoals": subgoals_data,
            "verification": verification_data,
            "error": task.error,
            "result": task.result,
            "selected_capability": task.selected_capability,
            "context": {
                "user_knowledge": task.context.get("user_knowledge", []),
                "relevant_experiences": task.context.get("relevant_experiences", []),
                "interpretation_metadata": task.context.get("interpretation_metadata", {}),
            },
        }

    @app.post("/api/agent/task/{task_id}/clarify")
    async def clarify_task(task_id: str, req: ClarifyRequest):
        """Resolves ambiguity for a task awaiting user choice."""
        try:
            task = await app.state.brain.clarify_task(task_id=task_id, choice=req.choice, await_completion=False)
            return {"task_id": task.task_id, "status": task.status.value}
        except KeyError:
            raise HTTPException(status_code=404, detail=f"Task {task_id} not found.")

    @app.post("/api/agent/task/{task_id}/confirm")
    async def confirm_task(task_id: str, req: ConfirmRequest):
        """Confirms or cancels an elevated action awaiting user confirmation."""
        try:
            task = await app.state.brain.confirm_task(
                task_id=task_id, confirmed=req.confirmed, await_completion=False
            )
            return {"task_id": task.task_id, "status": task.status.value}
        except KeyError:
            raise HTTPException(status_code=404, detail=f"Task {task_id} not found.")

    @app.post("/api/agent/task/{task_id}/stop")
    async def stop_task(task_id: str):
        """Stops or cancels a currently running task safely."""
        task = app.state.brain.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail=f"Task {task_id} not found.")
        from agent.brain.models import BrainEvent, BrainEventType, TaskStatus
        task.status = TaskStatus.FAILED
        task.error = "Task stopped by user."
        task.touch()
        await app.state.brain.event_bus.emit(BrainEvent(
            task_id=task.task_id,
            type=BrainEventType.TASK_FAILED,
            data={"reason": task.error},
        ))
        return {"task_id": task.task_id, "status": task.status.value}

    # --------------------------------------------------------------------------
    # Structured Memory Routes (User Model + Experience Engine)
    # --------------------------------------------------------------------------

    @app.get("/api/agent/memory")
    async def get_agent_memory():
        """Returns structured memory: User Model entities and Experience records."""
        brain = app.state.brain
        user_model_items = []
        if hasattr(brain, "user_model") and hasattr(brain.user_model, "store"):
            try:
                for item in brain.user_model.store.list_all():
                    user_model_items.append(item.to_dict())
            except Exception as e:
                logger.warning(f"Error querying user model store: {e}")

        experiences = []
        if hasattr(brain, "experience_service") and hasattr(brain.experience_service, "store"):
            try:
                for exp in brain.experience_service.store.list_all():
                    experiences.append(exp.to_dict())
            except Exception as e:
                logger.warning(f"Error querying experience store: {e}")

        return {
            "user_model": user_model_items,
            "experiences": experiences,
            "summary": {
                "user_model_count": len(user_model_items),
                "experiences_count": len(experiences),
            }
        }

    @app.post("/api/agent/memory/confirm")
    async def confirm_memory_item(req: MemoryConfirmRequest):
        """Promotes an inferred or candidate memory item to CONFIRMED."""
        brain = app.state.brain
        if req.type == "experience":
            if hasattr(brain, "experience_service"):
                try:
                    exp = brain.experience_service.confirm_experience(req.id)
                    return {"success": True, "item": exp.to_dict()}
                except Exception as e:
                    raise HTTPException(status_code=400, detail=str(e))
        else:
            if hasattr(brain, "user_model") and hasattr(brain.user_model, "store"):
                item = brain.user_model.store.get(req.id)
                if not item:
                    raise HTTPException(status_code=404, detail=f"Knowledge item {req.id} not found.")
                from agent.user_model.models import KnowledgeStatus
                item.status = KnowledgeStatus.CONFIRMED
                item.confidence = 1.0
                item.evidence.append("explicit_user_confirmation_in_ui")
                brain.user_model.store.save(item)
                return {"success": True, "item": item.to_dict()}
        raise HTTPException(status_code=400, detail="Unknown memory type or service unavailable.")

    # --------------------------------------------------------------------------
    # Discovered Desktop Applications Inventory Route
    # --------------------------------------------------------------------------

    @app.get("/api/agent/apps")
    async def get_discovered_apps(query: Optional[str] = None):
        """Returns detected Windows desktop applications and capability mappings."""
        from agent.capabilities.application_resolver import ApplicationResolver
        try:
            resolver = ApplicationResolver()
            if query:
                apps = resolver.search(query)
            else:
                apps = resolver.list_applications()
            return {
                "apps": [app.to_dict() for app in apps],
                "count": len(apps),
            }
        except Exception as e:
            logger.warning(f"Error resolving applications: {e}")
            return {"apps": [], "count": 0, "error": str(e)}

    # --------------------------------------------------------------------------
    # Sandboxed Filesystem Explorer Routes
    # --------------------------------------------------------------------------

    @app.get("/api/filesystem/browse")
    async def browse_filesystem(path: Optional[str] = None):
        """Safely lists files and directories within authorized roots."""
        from agent.capabilities.filesystem_roots import AuthorizedRootsManager, is_forbidden_system_path
        arm = AuthorizedRootsManager()
        allowed_roots = arm.load_roots()

        if not path or not path.strip():
            # Top-level roots list
            roots_meta = []
            for r in allowed_roots:
                if r.exists():
                    try:
                        stat = r.stat()
                        mtime = stat.st_mtime
                    except Exception:
                        mtime = None
                    roots_meta.append({
                        "name": r.name or str(r),
                        "path": str(r),
                        "is_dir": True,
                        "is_root": True,
                        "size": None,
                        "modified_at": mtime,
                        "extension": "",
                    })
            return {"current_path": "", "entries": roots_meta, "is_top_level": True}

        target = Path(path).resolve()
        is_allowed = any(target == r or target.is_relative_to(r) for r in allowed_roots)
        if not is_allowed:
            raise HTTPException(status_code=403, detail="Access denied: Path is outside authorized filesystem roots.")

        is_forb, reason = is_forbidden_system_path(target)
        if is_forb:
            raise HTTPException(status_code=403, detail=reason)

        if not target.exists() or not target.is_dir():
            raise HTTPException(status_code=404, detail="Directory not found.")

        entries = []
        try:
            for item in target.iterdir():
                try:
                    is_item_forb, _ = is_forbidden_system_path(item)
                    if is_item_forb:
                        continue
                    is_dir = item.is_dir()
                    stat = item.stat()
                    entries.append({
                        "name": item.name,
                        "path": str(item),
                        "is_dir": is_dir,
                        "size": stat.st_size if not is_dir else None,
                        "modified_at": stat.st_mtime,
                        "extension": item.suffix.lower() if not is_dir else "",
                    })
                except (PermissionError, OSError):
                    continue
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc))

        entries.sort(key=lambda e: (not e["is_dir"], e["name"].lower()))
        return {
            "current_path": str(target),
            "entries": entries,
            "is_top_level": False,
        }

    @app.post("/api/filesystem/reveal")
    async def reveal_in_explorer(req: FileActionRequest):
        """Reveals file or folder in native Windows Explorer."""
        target = Path(req.path).resolve()
        from agent.capabilities.filesystem_roots import AuthorizedRootsManager, is_forbidden_system_path
        arm = AuthorizedRootsManager()
        allowed_roots = arm.load_roots()
        if not any(target == r or target.is_relative_to(r) for r in allowed_roots):
            raise HTTPException(status_code=403, detail="Path is outside authorized roots.")
        is_forb, reason = is_forbidden_system_path(target)
        if is_forb:
            raise HTTPException(status_code=403, detail=reason)
        if not target.exists():
            raise HTTPException(status_code=404, detail="Target path does not exist.")

        import subprocess
        if sys.platform == "win32":
            try:
                if target.is_dir():
                    subprocess.Popen(["explorer", str(target)])
                else:
                    subprocess.Popen(["explorer", f"/select,{str(target)}"])
                return {"success": True, "message": f"Revealed {target.name}"}
            except Exception as e:
                return {"success": False, "message": str(e)}
        return {"success": False, "message": "Only supported on Windows"}

    @app.get("/api/filesystem/preview")
    async def preview_file(path: str):
        """Returns safe text preview of a file within authorized roots."""
        target = Path(path).resolve()
        from agent.capabilities.filesystem_roots import AuthorizedRootsManager, is_forbidden_system_path
        arm = AuthorizedRootsManager()
        allowed_roots = arm.load_roots()
        if not any(target == r or target.is_relative_to(r) for r in allowed_roots):
            raise HTTPException(status_code=403, detail="Path is outside authorized roots.")
        is_forb, reason = is_forbidden_system_path(target)
        if is_forb:
            raise HTTPException(status_code=403, detail=reason)
        if not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="File does not exist.")

        try:
            size = target.stat().st_size
            if size > 200 * 1024:
                with open(target, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read(50000) + "\n\n... [Truncated preview (file exceeds 50KB)]"
            else:
                with open(target, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
            return {
                "path": str(target),
                "name": target.name,
                "size": size,
                "content": content,
            }
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Failed to read file: {exc}")

    # --------------------------------------------------------------------------
    # Voice Interaction Routes (Step 18)
    # --------------------------------------------------------------------------

    @app.get("/api/voice/status")
    async def get_voice_status():
        """Returns availability and state of voice STT, TTS, and microphone."""
        return app.state.voice.get_status()

    @app.post("/api/voice/listen/start")
    async def voice_listen_start():
        """Begins push-to-talk microphone recording."""
        started = app.state.voice.start_listening()
        if not started:
            raise HTTPException(status_code=503, detail="Microphone is unavailable or failed to start.")
        return {"status": "listening", "state": app.state.voice.state.value}

    @app.post("/api/voice/listen/stop")
    async def voice_listen_stop(language: Optional[str] = None):
        """Stops push-to-talk recording and transcribes audio via STT."""
        res = await app.state.voice.stop_listening(language=language)
        return res.to_dict()

    @app.post("/api/voice/transcribe")
    async def voice_transcribe(request: Request, language: Optional[str] = None):
        """Transcribes uploaded audio bytes from the client or desktop GUI."""
        body = await request.body()
        if not body:
            raise HTTPException(status_code=400, detail="Audio payload cannot be empty.")
        target_lang = language or request.query_params.get("language") or "id"
        res = app.state.voice.transcribe_audio_bytes(body, language=target_lang)
        return res.to_dict()

    @app.post("/api/voice/command")
    async def voice_command(req: VoiceCommandRequest):
        """Submits transcribed voice command into the unified PersonalBrain pipeline."""
        text = req.text.strip() if req.text else ""
        if not text:
            raise HTTPException(status_code=400, detail="Voice command text cannot be empty.")
        task = await app.state.voice.execute_voice_command(
            command_text=text,
            context=req.context,
            await_completion=False,
        )
        return {
            "task_id": task.task_id,
            "status": task.status.value,
            "user_input": task.user_input,
            "created_at": task.created_at,
        }

    @app.post("/api/voice/speak")
    async def voice_speak(req: VoiceSpeakRequest):
        """Speaks given text aloud using local TTS provider."""
        res = app.state.voice.speak(req.text)
        return res.to_dict()

    @app.post("/api/voice/stop")
    async def voice_stop():
        """Immediately interrupts any active TTS speech output."""
        app.state.voice.stop_speaking()
        return {"status": "stopped", "state": app.state.voice.state.value}

    # --------------------------------------------------------------------------
    # Filesystem Root Management Routes (Step 19)
    # --------------------------------------------------------------------------

    @app.get("/api/filesystem/roots")
    async def get_filesystem_roots():
        """Returns authorized filesystem roots and metadata."""
        from agent.capabilities.filesystem_roots import AuthorizedRootsManager
        arm = AuthorizedRootsManager()
        return {"roots": arm.list_roots_metadata()}

    @app.post("/api/filesystem/grant_root")
    async def grant_filesystem_root(req: GrantRootRequest):
        """Grants access to a user-selected folder."""
        fs_cap = app.state.brain.registry.get("filesystem")
        if not fs_cap or not hasattr(fs_cap, "grant_root"):
            from agent.capabilities.filesystem_roots import AuthorizedRootsManager
            arm = AuthorizedRootsManager()
            success, msg = arm.grant_root(req.path)
        else:
            success, msg = fs_cap.grant_root(req.path)

        if not success:
            raise HTTPException(status_code=400, detail=msg)
        return {"success": True, "message": msg}

    # --------------------------------------------------------------------------
    # Browser Profiles Route (Step 19)
    # --------------------------------------------------------------------------

    @app.get("/api/browser/profiles")
    async def get_browser_profiles():
        """Returns discovered safe profile metadata for Chrome and Edge."""
        from agent.browser.profiles import BrowserProfileManager
        bpm = BrowserProfileManager()
        profiles = [p.to_dict() for p in bpm.list_profiles()]
        return {"profiles": profiles, "count": len(profiles)}

    # --------------------------------------------------------------------------
    # WebSocket Event Stream
    # --------------------------------------------------------------------------

    @app.websocket("/ws/agent")
    async def websocket_endpoint(websocket: WebSocket):
        await ws_manager.connect(websocket)
        try:
            while True:
                # Keepalive ping/pong
                data = await websocket.receive_text()
                if data == "ping":
                    await websocket.send_text("pong")
        except WebSocketDisconnect:
            ws_manager.disconnect(websocket)
        except Exception:
            ws_manager.disconnect(websocket)

    return app


# Default app instance for ASGI servers
app = create_app()
