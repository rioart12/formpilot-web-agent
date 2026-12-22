"""
Alexa+ Conversational Adapter for FormPilot.
Translates conversational user intents from Alexa+ into Model Context Protocol (MCP) tool invocations.
Supports both standard Alexa Skill JSON payloads and interactive Product Mode simulations.
"""

import json
import logging
from typing import Dict, Any, Optional, List
from pydantic import BaseModel

from mcp.server import FormPilotMCPServer

logger = logging.getLogger("FormPilot.AlexaAdapter")


class AlexaSkillRequest(BaseModel):
    version: str = "1.0"
    session: Optional[Dict[str, Any]] = None
    request: Dict[str, Any]


class AlexaAdapter:
    """
    Adapter between Alexa+ conversational interface and FormPilot MCP tools.
    Explicitly labeled as Simulated Alexa+ runtime adapter for local and web execution.
    """

    def __init__(self, mcp_server: Optional[FormPilotMCPServer] = None):
        from mcp.streamable_http import mcp_server as default_mcp
        self.mcp = mcp_server or default_mcp

    async def handle_alexa_request(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Handles standard Alexa Skill Request JSON and routes to MCP tools."""
        req = payload.get("request", {})
        req_type = req.get("type", "LaunchRequest")

        if req_type == "LaunchRequest":
            return self._build_alexa_response(
                speech_text="FormPilot is ready. Tell me what form or task you would like me to complete.",
                reprompt_text="You can say: Complete my scholarship application at Stanford with grant code LAB-992.",
                should_end_session=False,
                card_title="FormPilot Ready"
            )

        elif req_type == "IntentRequest":
            intent = req.get("intent", {})
            intent_name = intent.get("name", "")
            slots = intent.get("slots", {})

            if intent_name == "CompleteFormIntent":
                task_text = slots.get("TaskDescription", {}).get("value", "")
                url = slots.get("TargetUrl", {}).get("value", "/forms/d1_01_grant_scholarship.html")

                # Delegate to MCP workflow execution
                res = await self.execute_conversational_workflow(url=url, task_instruction=task_text)
                return self._build_alexa_response(
                    speech_text=res["speech_summary"],
                    should_end_session=True,
                    card_title="FormPilot Execution Complete",
                    card_content=f"Task: {task_text}\nResult: {res['status']}\nDiscovered: {res.get('discovered_rule', 'None')}"
                )

            elif intent_name == "AMAZON.HelpIntent":
                return self._build_alexa_response(
                    speech_text="FormPilot uses autonomous state discovery to inspect dynamic web forms, discover hidden requirements, and complete submissions. Give me a URL and task instruction to begin.",
                    should_end_session=False
                )

            elif intent_name in ("AMAZON.StopIntent", "AMAZON.CancelIntent"):
                return self._build_alexa_response(
                    speech_text="FormPilot execution cancelled.",
                    should_end_session=True
                )

            else:
                return self._build_alexa_response(
                    speech_text=f"I did not understand the intent {intent_name}. Please specify your form task.",
                    should_end_session=False
                )

        return self._build_alexa_response(
            speech_text="FormPilot received an unsupported request type.",
            should_end_session=True
        )

    async def execute_conversational_workflow(self, url: str, task_instruction: str) -> Dict[str, Any]:
        """
        Executes the canonical FormPilot workflow strictly via MCP tools:
        inspect_url -> initialize_session -> inspect_form -> interpret_task ->
        map_task_to_fields -> (generate_probe -> execute_safe_probe -> confirm_effect) ->
        fill_field -> validate_form -> request_submission_confirmation -> submit_form
        """
        transcript: List[Dict[str, Any]] = []

        # 1. inspect_url
        url_eval = await self.mcp.inspect_url(url)
        transcript.append({"tool": "inspect_url", "input": {"url": url}, "output": url_eval})
        if not url_eval.get("is_safe"):
            return {
                "status": "BLOCKED",
                "speech_summary": f"FormPilot halted: URL was rejected for safety reasons: {url_eval.get('rejection_reason')}",
                "transcript": transcript
            }

        # 2. interpret_task
        task_res = await self.mcp.interpret_task(task_instruction)
        transcript.append({"tool": "interpret_task", "input": {"task_instruction": task_instruction}, "output": task_res})
        user_profile = task_res.get("field_values", {})

        # 3. initialize_session
        init_res = await self.mcp.initialize_session(url=url, user_profile=user_profile, task_instruction=task_instruction)
        sid = init_res["session_id"]
        transcript.append({"tool": "initialize_session", "input": {"url": url, "session_id": sid}, "output": init_res})

        discovered_rule = None
        try:
            # 4. inspect_form
            inspection = await self.mcp.inspect_form(session_id=sid)
            transcript.append({"tool": "inspect_form", "input": {"session_id": sid}, "output": inspection})

            # 5. map_task_to_fields
            mapping = await self.mcp.map_task_to_fields(task_intent=task_res, session_id=sid)
            transcript.append({"tool": "map_task_to_fields", "input": {"task_intent": task_res}, "output": mapping})

            # 6. ASD probe cycle if goals remain unsatisfied
            missing_goals = inspection.get("missing_goals", [])
            for _ in range(5):
                if not missing_goals:
                    break
                probe_plan = await self.mcp.generate_probe(session_id=sid)
                transcript.append({"tool": "generate_probe", "input": {"session_id": sid}, "output": probe_plan})

                sel = probe_plan.get("selected_probe")
                if not sel:
                    break

                probe_res = await self.mcp.execute_safe_probe(
                    target=sel["target"],
                    value=sel["value"],
                    op=sel.get("op", "select"),
                    session_id=sid
                )
                transcript.append({"tool": "execute_safe_probe", "input": sel, "output": probe_res})

                if probe_res.get("confirmed_rules"):
                    rule = probe_res["confirmed_rules"][0]
                    discovered_rule = f"{rule['source']} -> {rule['effect']} -> {rule['target']}"
                    self.mcp.confirm_effect(
                        source=rule["source"],
                        condition_value=str(sel["value"]),
                        effect=rule["effect"],
                        target=rule["target"],
                        session_id=sid
                    )
                    transcript.append({
                        "tool": "confirm_effect",
                        "input": {"rule": discovered_rule},
                        "output": {"status": "confirmed"}
                    })
                    break

            # 7. fill_field for all mapped values across passes to handle revealed dependencies
            filled_fields = set()
            for _ in range(3):
                re_inspection = await self.mcp.inspect_form(session_id=sid)
                re_mapping = await self.mcp.map_task_to_fields(task_intent=task_res, session_id=sid)
                progress = False
                for field_id, val in re_mapping.get("mapped_fields", {}).items():
                    if field_id not in filled_fields and field_id in re_inspection.get("visible_field_ids", []):
                        fill_res = await self.mcp.fill_field(target=field_id, value=val, op="fill", session_id=sid)
                        transcript.append({"tool": "fill_field", "input": {"target": field_id, "value": val}, "output": fill_res})
                        filled_fields.add(field_id)
                        progress = True
                if not progress:
                    break

            # 8. validate_form
            val_res = await self.mcp.validate_form(session_id=sid)
            transcript.append({"tool": "validate_form", "input": {"session_id": sid}, "output": val_res})

            # 9. request_submission_confirmation
            conf_res = await self.mcp.request_submission_confirmation(session_id=sid)
            transcript.append({"tool": "request_submission_confirmation", "input": {"session_id": sid}, "output": conf_res})

            # 10. submit_form
            submit_res = await self.mcp.submit_form(session_id=sid)
            transcript.append({"tool": "submit_form", "input": {"session_id": sid}, "output": submit_res})

            summary = "FormPilot has completed and submitted your application."
            if discovered_rule:
                summary += f" One hidden dependency was discovered: {discovered_rule}."

            return {
                "status": "COMPLETE" if submit_res.get("submission_dispatched") else "FAILED",
                "speech_summary": summary,
                "session_id": sid,
                "discovered_rule": discovered_rule,
                "transcript": transcript,
            }

        finally:
            await self.mcp.close_session(session_id=sid)

    def _build_alexa_response(
        self,
        speech_text: str,
        reprompt_text: Optional[str] = None,
        should_end_session: bool = True,
        card_title: Optional[str] = None,
        card_content: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Constructs a compliant Alexa Skill response JSON object."""
        res: Dict[str, Any] = {
            "outputSpeech": {
                "type": "PlainText",
                "text": speech_text
            },
            "shouldEndSession": should_end_session
        }

        if reprompt_text:
            res["reprompt"] = {
                "outputSpeech": {
                    "type": "PlainText",
                    "text": reprompt_text
                }
            }

        if card_title:
            res["card"] = {
                "type": "Simple",
                "title": card_title,
                "content": card_content or speech_text
            }

        return {
            "version": "1.0",
            "response": res,
            "sessionAttributes": {
                "adapter": "FormPilot-AlexaPlus-Simulated-Adapter",
                "protocol": "MCP-2025-11-25"
            }
        }
