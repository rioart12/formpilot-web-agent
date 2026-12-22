"""
Test Suite for FormPilot Alexa+ Conversational Adapter.
Verifies Alexa Skill JSON payload handling, intent mapping, MCP tool delegation,
speech output generation, and simulated endpoints.
"""

import json
import pytest
import httpx
from pathlib import Path

from backend.main import app
from mcp.alexa_adapter import AlexaAdapter

BASE_DIR = Path(__file__).resolve().parent.parent
FORMS_DIR = BASE_DIR / "dynamic_form_bench" / "environments" / "forms" / "repaired"


@pytest.fixture
async def async_client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.mark.asyncio
async def test_alexa_launch_request():
    """Verifies LaunchRequest returns welcoming prompt and reprompt."""
    adapter = AlexaAdapter()
    req = {
        "version": "1.0",
        "request": {
            "type": "LaunchRequest",
            "requestId": "amzn1.echo-api.request.001"
        }
    }
    res = await adapter.handle_alexa_request(req)
    assert res["version"] == "1.0"
    speech = res["response"]["outputSpeech"]["text"]
    assert "FormPilot is ready" in speech
    assert res["response"]["shouldEndSession"] is False


@pytest.mark.asyncio
async def test_alexa_help_and_cancel_requests():
    """Verifies standard Amazon built-in intents."""
    adapter = AlexaAdapter()

    # Help Intent
    help_req = {
        "version": "1.0",
        "request": {
            "type": "IntentRequest",
            "intent": {"name": "AMAZON.HelpIntent"}
        }
    }
    help_res = await adapter.handle_alexa_request(help_req)
    assert "autonomous state discovery" in help_res["response"]["outputSpeech"]["text"]
    assert help_res["response"]["shouldEndSession"] is False

    # Stop Intent
    stop_req = {
        "version": "1.0",
        "request": {
            "type": "IntentRequest",
            "intent": {"name": "AMAZON.StopIntent"}
        }
    }
    stop_res = await adapter.handle_alexa_request(stop_req)
    assert "cancelled" in stop_res["response"]["outputSpeech"]["text"]
    assert stop_res["response"]["shouldEndSession"] is True


@pytest.mark.asyncio
async def test_alexa_complete_form_intent():
    """Verifies CompleteFormIntent triggers the full MCP tool execution pipeline."""
    adapter = AlexaAdapter()
    html_file = FORMS_DIR / "d1_01_grant_scholarship.html"
    file_uri = f"file:///{html_file.as_posix()}"

    intent_req = {
        "version": "1.0",
        "request": {
            "type": "IntentRequest",
            "intent": {
                "name": "CompleteFormIntent",
                "slots": {
                    "TaskDescription": {
                        "name": "TaskDescription",
                        "value": "Complete scholarship for Dr. Robert Chen at Stanford with lab grant code LAB-992"
                    },
                    "TargetUrl": {
                        "name": "TargetUrl",
                        "value": file_uri
                    }
                }
            }
        }
    }

    res = await adapter.handle_alexa_request(intent_req)
    assert res["version"] == "1.0"
    resp = res["response"]
    assert resp["shouldEndSession"] is True
    speech = resp["outputSpeech"]["text"]
    assert "FormPilot has completed and submitted your application" in speech
    assert "hidden dependency was discovered" in speech
    assert resp["card"]["title"] == "FormPilot Execution Complete"


@pytest.mark.asyncio
async def test_alexa_simulate_endpoint(async_client):
    """Verifies POST /api/alexa/simulate HTTP endpoint executes real MCP workflow."""
    html_file = FORMS_DIR / "d1_01_grant_scholarship.html"
    file_uri = f"file:///{html_file.as_posix()}"

    payload = {
        "url": file_uri,
        "task": "Complete scholarship for Dr. Robert Chen at Stanford with lab grant code LAB-992"
    }
    res = await async_client.post("/api/alexa/simulate", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "COMPLETE"
    assert "FormPilot has completed" in data["speech_summary"]
    assert len(data["transcript"]) >= 7

    # Verify MCP tool names in transcript
    tool_names = [step["tool"] for step in data["transcript"]]
    assert "inspect_url" in tool_names
    assert "interpret_task" in tool_names
    assert "inspect_form" in tool_names
    assert "execute_safe_probe" in tool_names
    assert "fill_field" in tool_names
    assert "submit_form" in tool_names


@pytest.mark.asyncio
async def test_alexa_unsafe_url_rejection():
    """Verifies that an unsafe URL safely halts the Alexa conversational workflow."""
    adapter = AlexaAdapter()
    res = await adapter.execute_conversational_workflow(
        url="file:///etc/shadow",
        task_instruction="Complete application"
    )
    assert res["status"] == "BLOCKED"
    assert "halted" in res["speech_summary"]
    assert "safety" in res["speech_summary"]
