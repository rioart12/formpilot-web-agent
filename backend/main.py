"""
FormPilot Backend Application (FastAPI + WebSocket).
Orchestrates ASD-Agent browser sessions and serves the frontend application.
"""

import asyncio
import json
import logging
import time
import uuid
from pathlib import Path
from typing import Dict, Any, Optional, List

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from playwright.async_api import async_playwright

from backend.orchestrator import SessionOrchestrator

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("FormPilot.Backend")

BASE_DIR = Path(__file__).resolve().parent.parent
FORMS_DIR = BASE_DIR / "dynamic_form_bench" / "environments" / "forms" / "repaired"
GT_DIR = BASE_DIR / "dynamic_form_bench" / "ground_truth_repaired"
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(title="FormPilot API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from mcp.streamable_http import router as mcp_router
from mcp.alexa_adapter import AlexaAdapter

app.include_router(mcp_router)

# Active session storage
ACTIVE_SESSIONS: Dict[str, SessionOrchestrator] = {}
ACTIVE_WEBSOCKETS: Dict[str, List[WebSocket]] = {}
SESSION_TASKS: Dict[str, asyncio.Task] = {}


class SessionStartRequest(BaseModel):
    scenario_id: Optional[str] = None
    target_url: Optional[str] = None
    user_profile: Optional[Dict[str, Any]] = None
    task_instruction: Optional[str] = None
    max_probes: int = 8
    mode: str = "autonomous"  # "autonomous" or "step"
    demo_mode: bool = False
    pacing_delay: float = 0.0


class ProductExecuteRequest(BaseModel):
    url: str
    task: str
    demo_mode: bool = False
    mode: str = "autonomous"
    pacing_delay: float = 0.0


@app.get("/api/health")
async def health_check():
    from backend.bedrock_provider import BedrockHypothesisProvider
    bedrock = BedrockHypothesisProvider()
    return {
        "status": "healthy",
        "service": "FormPilot",
        "bedrock_available": bedrock.is_available(),
        "mcp_transport": "Streamable HTTP (Spec 2025-11-25)",
        "active_sessions": len(ACTIVE_SESSIONS),
    }


class AlexaSimulationRequest(BaseModel):
    url: str
    task: str


@app.post("/api/alexa/simulate")
async def simulate_alexa_task(req: AlexaSimulationRequest):
    """Executes a conversational FormPilot workflow via MCP tools."""
    adapter = AlexaAdapter()
    return await adapter.execute_conversational_workflow(url=req.url, task_instruction=req.task)


@app.post("/api/alexa/skill")
async def handle_alexa_skill_request(payload: Dict[str, Any]):
    """Receives standard Alexa Skill Request JSON and routes through MCP."""
    adapter = AlexaAdapter()
    return await adapter.handle_alexa_request(payload)


@app.get("/api/scenarios")
async def list_scenarios():
    """Lists pre-configured benchmark scenarios for quick selection."""
    scenarios = []
    for gt_path in sorted(GT_DIR.glob("*.json")):
        try:
            data = json.loads(gt_path.read_text(encoding="utf-8"))
            scenarios.append({
                "id": data["form_id"],
                "category": data["category"],
                "subclass": data.get("subclass", ""),
                "title": data.get("title", data["form_id"]),
                "task_instruction": data["task_instruction"],
                "user_profile": data["user_profile"],
                "file_name": data["file_name"],
                "form_url": f"/forms/{data['file_name']}",
            })
        except Exception as e:
            logger.error(f"Error loading {gt_path}: {e}")
    return scenarios


async def _run_session_task(session_id: str, orchestrator: SessionOrchestrator):
    """Background runner for Playwright execution."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        try:
            # Map internal /forms/ to local file uri if needed
            target = orchestrator.target_url
            if target.startswith("/forms/"):
                fname = target.split("/forms/")[-1]
                local_file = FORMS_DIR / fname
                target = f"file:///{local_file.as_posix()}"
                orchestrator.target_url = target

            await orchestrator.run(page)
        except Exception as e:
            logger.exception(f"Session {session_id} task failed: {e}")
            await orchestrator.emit_event("EXECUTION_STOPPED", f"Internal error: {e}", {"error": str(e)})
        finally:
            await context.close()
            await browser.close()


@app.post("/api/sessions/start")
async def start_session(req: SessionStartRequest, background_tasks: BackgroundTasks):
    session_id = f"SES_{uuid.uuid4().hex[:8]}"

    # Load scenario defaults if specified
    if req.scenario_id:
        gt_file = GT_DIR / f"{req.scenario_id}.json"
        if gt_file.exists():
            gt_data = json.loads(gt_file.read_text(encoding="utf-8"))
            target_url = req.target_url or f"/forms/{gt_data['file_name']}"
            user_profile = req.user_profile or gt_data["user_profile"]
            task_instruction = req.task_instruction or gt_data["task_instruction"]
            form_id = gt_data["form_id"]
        else:
            raise HTTPException(status_code=404, detail="Scenario not found")
    else:
        target_url = req.target_url or "/forms/d1_01_grant_scholarship.html"
        user_profile = req.user_profile or {}
        task_instruction = req.task_instruction or "Complete form"
        form_id = "CUSTOM_FORM"

    async def event_broadcaster(event: Dict[str, Any]):
        if session_id in ACTIVE_WEBSOCKETS:
            dead_ws = []
            for ws in ACTIVE_WEBSOCKETS[session_id]:
                try:
                    await ws.send_text(json.dumps(event))
                except Exception:
                    dead_ws.append(ws)
            for d in dead_ws:
                ACTIVE_WEBSOCKETS[session_id].remove(d)

    orchestrator = SessionOrchestrator(
        session_id=session_id,
        form_id=form_id,
        target_url=target_url,
        user_profile=user_profile,
        task_instruction=task_instruction,
        max_probes=req.max_probes,
        mode=req.mode,
        demo_mode=req.demo_mode,
        event_callback=event_broadcaster,
        pacing_delay=req.pacing_delay,
    )

    ACTIVE_SESSIONS[session_id] = orchestrator
    ACTIVE_WEBSOCKETS[session_id] = []

    # Launch background task
    task = asyncio.create_task(_run_session_task(session_id, orchestrator))
    SESSION_TASKS[session_id] = task

    return {
        "session_id": session_id,
        "form_id": form_id,
        "target_url": target_url,
        "status": orchestrator.status.value,
        "mode": req.mode,
        "demo_mode": req.demo_mode,
        "task_fingerprint": orchestrator.task_fingerprint,
        "form_fingerprint": orchestrator.form_fingerprint,
    }


@app.post("/api/product/execute")
async def product_execute(req: ProductExecuteRequest, background_tasks: BackgroundTasks):
    """Primary Product Mode entry point: takes URL + natural language task."""
    from backend.url_safety import URLSafetyValidator
    validator = URLSafetyValidator(allow_local_dev=True)
    is_safe, norm_url, reason = validator.validate_url(req.url)
    if not is_safe:
        raise HTTPException(status_code=400, detail=f"Invalid or unsafe URL: {reason}")

    start_req = SessionStartRequest(
        scenario_id=None,
        target_url=req.url,
        task_instruction=req.task,
        demo_mode=req.demo_mode,
        mode=req.mode,
        pacing_delay=req.pacing_delay,
    )
    return await start_session(start_req, background_tasks)


@app.get("/api/sessions/{session_id}")
async def get_session(session_id: str):
    if session_id not in ACTIVE_SESSIONS:
        raise HTTPException(status_code=404, detail="Session not found")
    orc = ACTIVE_SESSIONS[session_id]
    return {
        "session_id": orc.session_id,
        "status": orc.status.value,
        "is_paused": orc.is_paused,
        "human_takeover": orc.human_takeover,
        "unfulfilled_goals": orc.unfulfilled_goals,
        "confirmed_rules": orc.confirmed_rules,
        "active_hypothesis": orc.active_hypothesis,
        "recent_delta": orc.recent_delta,
        "metrics": orc.metrics,
        "events_count": len(orc.events_log),
        "events": orc.events_log,
    }


@app.post("/api/sessions/{session_id}/step")
async def step_session(session_id: str):
    if session_id not in ACTIVE_SESSIONS:
        raise HTTPException(status_code=404, detail="Session not found")
    ACTIVE_SESSIONS[session_id].step()
    return {"status": "stepping"}


@app.post("/api/sessions/{session_id}/pause")
async def pause_session(session_id: str):
    if session_id not in ACTIVE_SESSIONS:
        raise HTTPException(status_code=404, detail="Session not found")
    ACTIVE_SESSIONS[session_id].pause()
    return {"status": "paused"}


@app.post("/api/sessions/{session_id}/resume")
async def resume_session(session_id: str):
    if session_id not in ACTIVE_SESSIONS:
        raise HTTPException(status_code=404, detail="Session not found")
    ACTIVE_SESSIONS[session_id].resume()
    return {"status": "resumed"}


@app.post("/api/sessions/{session_id}/takeover")
async def takeover_session(session_id: str):
    if session_id not in ACTIVE_SESSIONS:
        raise HTTPException(status_code=404, detail="Session not found")
    ACTIVE_SESSIONS[session_id].takeover()
    return {"status": "human_takeover_enabled"}


@app.post("/api/sessions/{session_id}/stop")
async def stop_session(session_id: str):
    if session_id not in ACTIVE_SESSIONS:
        raise HTTPException(status_code=404, detail="Session not found")
    ACTIVE_SESSIONS[session_id].stop()
    return {"status": "stopped"}


@app.post("/api/sessions/{session_id}/confirm-submit")
async def confirm_session_submit(session_id: str):
    if session_id not in ACTIVE_SESSIONS:
        raise HTTPException(status_code=404, detail="Session not found")
    ACTIVE_SESSIONS[session_id].confirm_submit()
    return {"status": "submit_confirmed", "session_id": session_id}


@app.get("/api/sessions/{session_id}/graph")
async def get_session_graph(session_id: str):
    if session_id not in ACTIVE_SESSIONS:
        raise HTTPException(status_code=404, detail="Session not found")
    return {
        "session_id": session_id,
        "confirmed_rules": ACTIVE_SESSIONS[session_id].confirmed_rules,
    }


@app.websocket("/ws/{session_id}")
async def session_websocket(websocket: WebSocket, session_id: str):
    await websocket.accept()
    if session_id not in ACTIVE_WEBSOCKETS:
        ACTIVE_WEBSOCKETS[session_id] = []
    ACTIVE_WEBSOCKETS[session_id].append(websocket)

    # Send historical events if any
    if session_id in ACTIVE_SESSIONS:
        orc = ACTIVE_SESSIONS[session_id]
        for evt in orc.events_log:
            await websocket.send_text(json.dumps(evt))

    try:
        while True:
            data = await websocket.receive_text()
            try:
                cmd = json.loads(data)
                action = cmd.get("action")
                if session_id in ACTIVE_SESSIONS:
                    orc = ACTIVE_SESSIONS[session_id]
                    if action == "STEP":
                        orc.step()
                    elif action == "PAUSE":
                        orc.pause()
                    elif action == "RESUME":
                        orc.resume()
                    elif action == "TAKEOVER":
                        orc.takeover()
                    elif action == "STOP":
                        orc.stop()
                    elif action == "CONFIRM_SUBMIT":
                        orc.confirm_submit()
            except Exception as e:
                logger.error(f"Error handling ws message: {e}")
    except WebSocketDisconnect:
        if session_id in ACTIVE_WEBSOCKETS and websocket in ACTIVE_WEBSOCKETS[session_id]:
            ACTIVE_WEBSOCKETS[session_id].remove(websocket)


# Mount static forms directory
# ===========================================================================
# Personal Cognitive Agent (PCA) — Step 2
# New routes added below. All existing FormPilot routes above are unchanged.
# ===========================================================================

from agent.brain.personal_brain import PersonalBrain
from agent.brain.models import AgentTask, CapabilityStatus
from agent.experience.models import ExperienceScope, ExperienceStatus
from agent.user_model.models import KnowledgeCategory, KnowledgeScope, KnowledgeStatus

# Single PersonalBrain instance for the application lifetime.
_brain = PersonalBrain()


class AgentTaskRequest(BaseModel):
    user_input: str
    context: Optional[Dict[str, Any]] = None


@app.post("/api/agent/task")
async def create_agent_task(req: AgentTaskRequest):
    """Submit a task to PersonalBrain. Returns immediately; track progress via WebSocket."""
    task = await _brain.submit_task(req.user_input, req.context or {})
    return {
        "task_id": task.task_id,
        "status": task.status.value,
        "created_at": task.created_at,
    }


@app.get("/api/agent/task/{task_id}")
async def get_agent_task(task_id: str):
    """Return the current state of a PCA task."""
    task = _brain.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task.model_dump()


@app.get("/api/agent/capabilities")
async def list_agent_capabilities():
    """List all registered capabilities and their current availability."""
    return [cap.model_dump() for cap in _brain.list_capabilities()]


@app.websocket("/ws/agent/{task_id}")
async def agent_task_websocket(websocket: WebSocket, task_id: str):
    """
    Real-time BrainEvent stream for a PCA task.

    Sends historical events on connect, then live events as they arrive.
    Mirrors the pattern used by /ws/{session_id} for FormPilot sessions.
    """
    await websocket.accept()

    task = _brain.get_task(task_id)
    if task is None:
        await websocket.send_text(json.dumps({"error": "task_not_found", "task_id": task_id}))
        await websocket.close()
        return

    # Replay historical events to the new subscriber.
    for evt in _brain.event_bus.get_history(task_id):
        try:
            await websocket.send_text(json.dumps(evt.to_dict()))
        except Exception:
            break

    # Subscribe to future events.
    async def _ws_subscriber(event):
        try:
            await websocket.send_text(json.dumps(event.to_dict()))
        except Exception:
            pass

    _brain.event_bus.subscribe(task_id, _ws_subscriber)

    try:
        # Hold the connection open until the client disconnects.
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        _brain.event_bus.unsubscribe(task_id, _ws_subscriber)


@app.get("/api/agent/knowledge")
async def list_agent_knowledge(
    status: Optional[str] = None,
    category: Optional[str] = None,
    scope: Optional[str] = None,
):
    """List knowledge items stored in the User Model."""
    status_enum = KnowledgeStatus(status) if status else None
    cat_enum = KnowledgeCategory(category) if category else None
    scope_enum = KnowledgeScope(scope) if scope else None
    items = _brain.user_model.list_items(status=status_enum, category=cat_enum, scope=scope_enum)
    return [item.to_dict() for item in items]


@app.post("/api/agent/knowledge/{item_id}/confirm")
async def confirm_agent_knowledge(item_id: str):
    """Explicitly confirm a candidate knowledge item."""
    try:
        confirmed = _brain.user_model.confirm_candidate(item_id)
        return {"status": "confirmed", "item": confirmed.to_dict()}
    except KeyError:
        raise HTTPException(status_code=404, detail="Knowledge item not found")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/agent/experiences")
async def list_agent_experiences(
    status: Optional[str] = None,
    scope: Optional[str] = None,
):
    """List experience records stored in the Experience Engine."""
    status_enum = ExperienceStatus(status) if status else None
    scope_enum = ExperienceScope(scope) if scope else None
    items = _brain.experience_service.list_experiences(status=status_enum, scope=scope_enum)
    return [item.to_dict() for item in items]


@app.get("/api/agent/experiences/{experience_id}")
async def get_agent_experience(experience_id: str):
    """Retrieve a single ExperienceRecord by ID."""
    item = _brain.experience_service.get_experience(experience_id)
    if not item:
        raise HTTPException(status_code=404, detail="Experience record not found")
    return item.to_dict()


@app.post("/api/agent/experiences/{experience_id}/validate")
async def validate_agent_experience(experience_id: str):
    """Explicitly validate a candidate experience record."""
    try:
        validated = _brain.experience_service.validate_experience(experience_id)
        return {"status": "validated", "item": validated.to_dict()}
    except KeyError:
        raise HTTPException(status_code=404, detail="Experience record not found")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class TaskFeedbackRequest(BaseModel):
    type: str  # "CORRECTION", "POSITIVE", "NEGATIVE"
    message: str


@app.post("/api/agent/task/{task_id}/feedback")
async def submit_task_feedback(task_id: str, req: TaskFeedbackRequest):
    """
    Submits user feedback (e.g. correction) on a completed task.
    Triggers deterministic reflection and creates an ExperienceRecord candidate if appropriate.
    """
    try:
        candidate = await _brain.record_task_feedback(
            task_id=task_id,
            feedback={"type": req.type, "message": req.message},
        )
        return {
            "status": "feedback_recorded",
            "candidate_created": candidate is not None,
            "candidate": candidate.to_dict() if candidate else None,
        }
    except KeyError:
        raise HTTPException(status_code=404, detail="Task not found")


class TaskClarifyRequest(BaseModel):
    choice: str


@app.post("/api/agent/task/{task_id}/clarify")
async def clarify_task_endpoint(task_id: str, req: TaskClarifyRequest):
    """
    Submits user clarification for a task awaiting input.
    """
    try:
        task = await _brain.clarify_task(task_id=task_id, choice=req.choice)
        return {
            "status": "clarification_submitted",
            "task_id": task.task_id,
            "task_status": task.status.value,
        }
    except KeyError:
        raise HTTPException(status_code=404, detail="Task not found")


class TaskConfirmRequest(BaseModel):
    confirmed: bool = True


@app.post("/api/agent/task/{task_id}/confirm")
async def confirm_task_endpoint(task_id: str, req: TaskConfirmRequest):
    """
    Submits user confirmation for an elevated/destructive action awaiting input.
    """
    try:
        task = await _brain.confirm_task(task_id=task_id, confirmed=req.confirmed)
        return {
            "status": "confirmation_submitted",
            "task_id": task.task_id,
            "confirmed": req.confirmed,
            "task_status": task.status.value,
        }
    except KeyError:
        raise HTTPException(status_code=404, detail="Task not found")


class TerminalRunRequest(BaseModel):
    command: List[str]
    working_directory: Optional[str] = None
    confirmed: bool = False
    timeout_seconds: Optional[int] = None


@app.post("/api/agent/terminal/run")
async def run_terminal_command(req: TerminalRunRequest):
    """
    Controlled terminal execution endpoint.
    Delegates directly to sandboxed TerminalCapability.
    """
    term = _brain.registry.get("terminal")
    if not term or term.status != CapabilityStatus.AVAILABLE:
        raise HTTPException(
            status_code=503,
            detail="Terminal capability is not configured with an allowed workspace root.",
        )
    result = term.run_command(
        command=req.command,
        working_directory=req.working_directory,
        confirmed=req.confirmed,
        timeout_seconds=req.timeout_seconds,
    )
    return result


class PermissionGrantRequest(BaseModel):
    action: Optional[str] = None
    description: Optional[str] = ""
    details: Optional[Dict[str, Any]] = None


class PermissionRevokeRequest(BaseModel):
    action: Optional[str] = None
    reason: Optional[str] = ""


@app.get("/api/agent/permissions")
async def list_agent_permissions():
    """List capability permissions managed by PermissionService."""
    return [perm.to_dict() for perm in _brain.permissions.list_permissions()]


@app.post("/api/agent/permissions/{capability}")
async def grant_agent_permission(capability: str, req: Optional[PermissionGrantRequest] = None):
    """Grant governance permission for a capability and optional action."""
    action = req.action if req else None
    desc = req.description if req and req.description else ""
    details = req.details if req else None
    perm = _brain.permissions.grant(
        capability=capability,
        action=action,
        description=desc,
        details=details,
    )
    return {"status": "granted", "permission": perm.to_dict()}


@app.post("/api/agent/permissions/{capability}/revoke")
async def revoke_agent_permission(capability: str, req: Optional[PermissionRevokeRequest] = None):
    """Revoke governance permission for a capability and optional action."""
    action = req.action if req else None
    reason = req.reason if req and req.reason else ""
    perm = _brain.permissions.revoke(
        capability=capability,
        action=action,
        reason=reason,
    )
    return {"status": "revoked", "permission": perm.to_dict()}


@app.get("/api/agent/desktop/applications")
async def list_desktop_applications():
    """List discovered Windows desktop applications."""
    cap = _brain.registry.get("desktop_app")
    if not cap or not hasattr(cap, "resolver"):
        raise HTTPException(status_code=503, detail="Desktop application capability is not registered.")
    apps = cap.resolver.list_applications()
    return {
        "status": "success",
        "count": len(apps),
        "applications": [a.to_dict() for a in apps],
    }


# ---------------------------------------------------------------------------
# End of PCA routes — existing mounts below are unchanged
# ---------------------------------------------------------------------------

app.mount("/forms", StaticFiles(directory=str(FORMS_DIR)), name="forms")

# Mount frontend directory if it exists
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/")
    async def serve_index():
        return FileResponse(FRONTEND_DIR / "index.html")

    @app.get("/research")
    async def serve_research():
        return FileResponse(FRONTEND_DIR / "research.html")

    @app.get("/{form_name}.html")
    async def serve_form_html(form_name: str):
        form_file = FORMS_DIR / f"{form_name}.html"
        if form_file.exists():
            return FileResponse(form_file)
        frontend_file = FRONTEND_DIR / f"{form_name}.html"
        if frontend_file.exists():
            return FileResponse(frontend_file)
        raise HTTPException(status_code=404, detail=f"File {form_name}.html not found")

    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


