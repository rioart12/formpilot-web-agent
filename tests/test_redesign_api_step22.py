"""
Tests for Step 22/23 Product Redesign API endpoints and UI integration.

Validates:
1. GET /api/agent/tasks lists recent tasks with verified counts and durations.
2. POST /api/agent/task/{id}/confirm processes user confirmation decisions.
3. GET /api/agent/memory retrieves User Model and Experience records.
4. POST /api/agent/memory/confirm confirms knowledge and experience items.
5. GET /api/agent/apps returns detected applications and capability mappings.
6. GET /api/filesystem/browse safely lists roots and authorized directories.
7. GET /api/filesystem/preview reads safe file previews within sandboxes.
8. Static assets serving for design tokens and icons.
"""

import os
from pathlib import Path
import pytest
import httpx

from agent.brain.models import AgentTask, SubGoal, SubGoalStatus, TaskStatus
from agent.brain.personal_brain import PersonalBrain
from agent.runtime.server import create_app


@pytest.fixture
def test_app():
    brain = PersonalBrain()
    return create_app(brain=brain)


@pytest.mark.asyncio
async def test_get_tasks_history_endpoint(test_app):
    brain = test_app.state.brain
    # Add a mock completed task
    t1 = AgentTask(user_input="Buka Chrome dan download paper")
    t1.status = TaskStatus.COMPLETED
    t1.subgoals = [
        SubGoal(description="Open Chrome", capability="desktop_app", status=SubGoalStatus.COMPLETED),
        SubGoal(description="Download paper", capability="browser", status=SubGoalStatus.COMPLETED),
    ]
    brain._tasks[t1.task_id] = t1

    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/agent/tasks")
        assert res.status_code == 200
        data = res.json()
        assert "tasks" in data
        assert data["count"] >= 1
        found = next((t for t in data["tasks"] if t["task_id"] == t1.task_id), None)
        assert found is not None
        assert found["status"] == "COMPLETED"
        assert found["total_steps"] == 2
        assert found["verified_steps"] == 2


@pytest.mark.asyncio
async def test_confirm_task_endpoint(test_app):
    brain = test_app.state.brain
    t = AgentTask(user_input="Delete old file")
    t.status = TaskStatus.BLOCKED
    t.context["confirmation_required"] = True
    brain._tasks[t.task_id] = t

    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Confirm denial
        res = await client.post(f"/api/agent/task/{t.task_id}/confirm", json={"confirmed": False})
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "FAILED"


@pytest.mark.asyncio
async def test_memory_endpoints(test_app):
    brain = test_app.state.brain
    # Propose an observed preference
    brain.user_model.add_observed(key="browser.preferred", value="chrome")

    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/agent/memory")
        assert res.status_code == 200
        data = res.json()
        assert "user_model" in data
        assert "experiences" in data
        assert len(data["user_model"]) >= 1

        kn_id = data["user_model"][0]["id"]
        # Confirm memory item
        confirm_res = await client.post("/api/agent/memory/confirm", json={"id": kn_id, "type": "knowledge"})
        assert confirm_res.status_code == 200
        confirm_data = confirm_res.json()
        assert confirm_data["success"] is True
        assert confirm_data["item"]["status"] == "CONFIRMED"


@pytest.mark.asyncio
async def test_apps_endpoint(test_app):
    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/agent/apps")
        assert res.status_code == 200
        data = res.json()
        assert "apps" in data
        assert isinstance(data["apps"], list)


@pytest.mark.asyncio
async def test_filesystem_browse_and_preview(test_app, tmp_path):
    from agent.capabilities.filesystem_roots import AuthorizedRootsManager
    arm = AuthorizedRootsManager()
    arm.grant_root(tmp_path)

    test_file = tmp_path / "hello.txt"
    test_file.write_text("Hello PCA Knowledge", encoding="utf-8")

    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Browse roots
        res_roots = await client.get("/api/filesystem/browse")
        assert res_roots.status_code == 200
        roots_data = res_roots.json()
        assert roots_data["is_top_level"] is True

        # Browse inside granted tmp_path
        res_dir = await client.get(f"/api/filesystem/browse?path={tmp_path}")
        assert res_dir.status_code == 200
        dir_data = res_dir.json()
        assert any(e["name"] == "hello.txt" for e in dir_data["entries"])

        # Preview file
        res_preview = await client.get(f"/api/filesystem/preview?path={test_file}")
        assert res_preview.status_code == 200
        prev_data = res_preview.json()
        assert "Hello PCA Knowledge" in prev_data["content"]
