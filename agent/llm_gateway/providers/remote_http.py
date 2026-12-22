"""
Remote HTTP Provider for PCA LLM Gateway.
Dispatches requests to external or remote-hosted LLM endpoints with privacy firewall filtering.
"""

import asyncio
import json
import logging
import os
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from agent.llm_gateway.models import (
    LLMPlanOutput,
    LLMRequest,
    LLMResponse,
    LLMSubtaskSpec,
)
from agent.llm_gateway.privacy import PrivacyFirewall
from agent.llm_gateway.providers.base import BaseLLMProvider

logger = logging.getLogger("PCA.RemoteHTTPProvider")


class RemoteHTTPProvider(BaseLLMProvider):
    """
    Remote LLM inference provider communicating over standard HTTP/JSON.
    Supports OpenAI-compatible chat endpoints and custom PCA planning endpoints.
    """

    def __init__(
        self,
        endpoint_url: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout_seconds: float = 12.0,
    ) -> None:
        self.endpoint_url = (
            endpoint_url
            or os.environ.get("PCA_LLM_REMOTE_URL", "")
        ).strip()
        self.api_key = (
            api_key
            or os.environ.get("PCA_LLM_REMOTE_KEY", "")
        ).strip()
        self.timeout_seconds = float(
            os.environ.get("PCA_LLM_TIMEOUT", str(timeout_seconds))
        )
        self.total_requests = 0
        self.successful_requests = 0
        self.last_latency_ms = 0.0

    @property
    def name(self) -> str:
        return "remote_http"

    def is_available(self) -> bool:
        """Returns True if a remote endpoint URL is explicitly configured."""
        return bool(self.endpoint_url and self.endpoint_url.startswith("http"))

    async def generate_plan(self, request: LLMRequest) -> LLMResponse:
        """
        Sends prompt through PrivacyFirewall and submits to remote endpoint.
        """
        start_time = time.perf_counter()
        self.total_requests += 1

        if not self.is_available():
            return LLMResponse(
                success=False,
                error="Remote endpoint URL is not configured (set PCA_LLM_REMOTE_URL).",
                provider=self.name,
                latency_ms=0.0,
            )

        # Apply Privacy Firewall to prompt and context
        safe_prompt = PrivacyFirewall.sanitize_text(request.user_prompt)
        safe_context = PrivacyFirewall.sanitize_context(request.context)

        payload = {
            "prompt": safe_prompt,
            "context": safe_context,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "system_instruction": (
                "You are the PCA Task Planning Engine. Analyze the user instruction and return "
                "a strict JSON object containing 'user_goal', 'requested_actions', and 'subtasks'. "
                "Capabilities available: desktop_app, browser, filesystem, terminal."
            ),
        }

        try:
            raw_response = await asyncio.to_thread(
                self._dispatch_http_request,
                self.endpoint_url,
                payload,
                self.api_key,
                self.timeout_seconds,
            )
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            self.last_latency_ms = elapsed_ms

            plan_output = self._parse_payload_to_plan(raw_response)
            self.successful_requests += 1

            return LLMResponse(
                success=True,
                plan=plan_output,
                provider=self.name,
                latency_ms=elapsed_ms,
            )

        except urllib.error.HTTPError as exc:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            error_msg = f"Remote LLM HTTP Error {exc.code}: {exc.reason}"
            logger.warning("%s (endpoint: %s)", error_msg, self.endpoint_url)
            return LLMResponse(
                success=False,
                error=error_msg,
                provider=self.name,
                latency_ms=elapsed_ms,
            )

        except urllib.error.URLError as exc:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            error_msg = f"Remote LLM Connection Error: {exc.reason}"
            logger.warning("%s (endpoint: %s)", error_msg, self.endpoint_url)
            return LLMResponse(
                success=False,
                error=error_msg,
                provider=self.name,
                latency_ms=elapsed_ms,
            )

        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            error_msg = f"Remote LLM Unexpected Error: {str(exc)}"
            logger.exception("Remote LLM failed: %s", exc)
            return LLMResponse(
                success=False,
                error=error_msg,
                provider=self.name,
                latency_ms=elapsed_ms,
            )

    @staticmethod
    def _dispatch_http_request(
        url: str,
        payload: Dict[str, Any],
        api_key: str,
        timeout: float,
    ) -> Dict[str, Any]:
        """Synchronous HTTP dispatch executed inside worker thread."""
        req_data = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "PCA-Agent/1.0",
        }
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        req = urllib.request.Request(url, data=req_data, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body)

    @staticmethod
    def _parse_payload_to_plan(data: Dict[str, Any]) -> LLMPlanOutput:
        """Parses generic dictionary response into LLMPlanOutput."""
        # Handle OpenAI-style choices format if present
        if "choices" in data and isinstance(data["choices"], list) and data["choices"]:
            choice = data["choices"][0]
            if "message" in choice and "content" in choice["message"]:
                content = choice["message"]["content"]
                if isinstance(content, str):
                    try:
                        data = json.loads(content)
                    except json.JSONDecodeError:
                        pass

        user_goal = str(data.get("user_goal") or data.get("goal") or "")
        actions = list(data.get("requested_actions") or data.get("actions") or [])
        subtasks_data = list(data.get("subtasks") or data.get("steps") or [])

        subtasks: List[LLMSubtaskSpec] = []
        for idx, item in enumerate(subtasks_data, start=1):
            if isinstance(item, dict):
                subtasks.append(
                    LLMSubtaskSpec(
                        id=int(item.get("id", idx)),
                        description=str(item.get("description", f"Subtask {idx}")),
                        capability=str(item.get("capability", "terminal")),
                        action=str(item.get("action", "execute_command")),
                        target=item.get("target"),
                        parameters=dict(item.get("parameters") or item.get("params") or {}),
                        depends_on=list(item.get("depends_on") or []),
                        condition=item.get("condition"),
                    )
                )

        return LLMPlanOutput(
            user_goal=user_goal,
            requested_actions=actions,
            subtasks=subtasks,
            reasoning=data.get("reasoning"),
            raw_response=json.dumps(data) if isinstance(data, dict) else str(data),
        )

    def get_status(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "available": self.is_available(),
            "endpoint_url": self.endpoint_url if self.endpoint_url else "NOT_CONFIGURED",
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "last_latency_ms": round(self.last_latency_ms, 2),
        }
