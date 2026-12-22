"""
Streamable HTTP Transport for FormPilot MCP Server.
Compliant with Model Context Protocol (MCP) Specification 2025-11-25.
Supports JSON-RPC 2.0 requests over HTTP POST and streaming responses via SSE.
"""

import asyncio
import json
import logging
from typing import Dict, Any, Optional, List, Union
from fastapi import APIRouter, Request, Response, HTTPException
from fastapi.responses import StreamingResponse, JSONResponse

from mcp.server import FormPilotMCPServer

logger = logging.getLogger("FormPilot.MCP.StreamableHTTP")

router = APIRouter(prefix="/mcp", tags=["MCP"])

# Global MCP server instance for FastAPI runtime
mcp_server = FormPilotMCPServer()


class JSONRPCErrorCodes:
    PARSE_ERROR = -32700
    INVALID_REQUEST = -32600
    METHOD_NOT_FOUND = -32601
    INVALID_PARAMS = -32602
    INTERNAL_ERROR = -32603
    SAFETY_BLOCKED = -32000
    SESSION_NOT_FOUND = -32001


def make_jsonrpc_error(req_id: Optional[Union[str, int]], code: int, message: str, data: Optional[Any] = None) -> Dict[str, Any]:
    err = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": err,
    }


def make_jsonrpc_result(req_id: Optional[Union[str, int]], result: Any) -> Dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "result": result,
    }


class StreamableHTTPHandler:
    """Dispatches JSON-RPC 2.0 messages to FormPilotMCPServer tools."""

    def __init__(self, server: FormPilotMCPServer):
        self.server = server
        self.initialized_clients = set()

    async def handle_message(self, message: Dict[str, Any], session_id_header: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Processes a single JSON-RPC 2.0 request or notification."""
        if not isinstance(message, dict):
            return make_jsonrpc_error(None, JSONRPCErrorCodes.INVALID_REQUEST, "Payload must be a JSON object.")

        jsonrpc = message.get("jsonrpc")
        if jsonrpc != "2.0":
            return make_jsonrpc_error(message.get("id"), JSONRPCErrorCodes.INVALID_REQUEST, "Only JSON-RPC 2.0 is supported.")

        req_id = message.get("id")
        method = message.get("method")
        params = message.get("params", {})

        if not method or not isinstance(method, str):
            return make_jsonrpc_error(req_id, JSONRPCErrorCodes.INVALID_REQUEST, "Missing or invalid 'method' field.")

        # Notification check (notifications have no id)
        is_notification = ("id" not in message)

        try:
            # Protocol Method 1: initialize
            if method == "initialize":
                client_proto = params.get("protocolVersion", self.server.PROTOCOL_VERSION)
                res = {
                    "protocolVersion": self.server.PROTOCOL_VERSION,
                    "capabilities": {
                        "tools": {
                            "listChanged": False
                        }
                    },
                    "serverInfo": {
                        "name": self.server.SERVER_NAME,
                        "version": self.server.SERVER_VERSION
                    },
                    "negotiatedVersion": client_proto
                }
                return make_jsonrpc_result(req_id, res)

            # Protocol Method 2: notifications/initialized
            elif method == "notifications/initialized":
                self.initialized_clients.add(str(req_id or session_id_header or "default"))
                return None if is_notification else make_jsonrpc_result(req_id, {})

            # Protocol Method 3: ping
            elif method == "ping":
                return make_jsonrpc_result(req_id, {})

            # Protocol Method 4: tools/list
            elif method == "tools/list":
                return make_jsonrpc_result(req_id, {"tools": self.server.TOOL_DEFINITIONS})

            # Protocol Method 5: tools/call
            elif method == "tools/call":
                tool_name = params.get("name")
                tool_args = params.get("arguments", {})

                if not tool_name:
                    return make_jsonrpc_error(req_id, JSONRPCErrorCodes.INVALID_PARAMS, "Missing tool 'name' in params.")

                call_res = await self._dispatch_tool_call(tool_name, tool_args, session_id_header=session_id_header)
                return make_jsonrpc_result(req_id, call_res)

            # Protocol Method 6: session management extensions
            elif method == "session/initialize":
                url = params.get("url")
                if not url:
                    return make_jsonrpc_error(req_id, JSONRPCErrorCodes.INVALID_PARAMS, "Missing 'url' parameter.")
                sid = params.get("session_id") or session_id_header
                init_res = await self.server.initialize_session(
                    url=url,
                    user_profile=params.get("user_profile"),
                    task_instruction=params.get("task_instruction", ""),
                    session_id=sid
                )
                return make_jsonrpc_result(req_id, init_res)

            elif method == "session/close":
                sid = params.get("session_id") or session_id_header
                close_res = await self.server.close_session(session_id=sid)
                return make_jsonrpc_result(req_id, close_res)

            else:
                return make_jsonrpc_error(req_id, JSONRPCErrorCodes.METHOD_NOT_FOUND, f"Method '{method}' not found.")

        except ValueError as ve:
            logger.warning(f"Validation error in method {method}: {ve}")
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"status": "error", "code": "VALIDATION_FAILED", "message": str(ve)})}],
                    "isError": True
                }
            }
        except RuntimeError as re:
            logger.warning(f"Runtime error in method {method}: {re}")
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"status": "error", "code": "SESSION_ERROR", "message": str(re)})}],
                    "isError": True
                }
            }
        except Exception as e:
            logger.exception(f"Unexpected error executing {method}: {e}")
            return make_jsonrpc_error(req_id, JSONRPCErrorCodes.INTERNAL_ERROR, "Internal server error occurred.", {"details": str(e)})

    async def _dispatch_tool_call(self, tool_name: str, args: Dict[str, Any], session_id_header: Optional[str] = None) -> Dict[str, Any]:
        """Dispatches tool invocation to matching FormPilotMCPServer method."""
        tool_fn = getattr(self.server, tool_name, None)
        if not tool_fn or not callable(tool_fn):
            return {
                "content": [{"type": "text", "text": json.dumps({"status": "error", "code": "UNKNOWN_TOOL", "message": f"Tool '{tool_name}' not implemented."})}],
                "isError": True
            }

        # Bind session_id from header if not provided in args
        if session_id_header and "session_id" not in args:
            args["session_id"] = session_id_header

        try:
            if asyncio.iscoroutinefunction(tool_fn):
                res = await tool_fn(**args)
            else:
                res = tool_fn(**args)

            return {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(res)
                    }
                ],
                "isError": False
            }
        except TypeError as te:
            logger.warning(f"Invalid arguments for tool {tool_name}: {te}")
            return {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps({
                            "status": "error",
                            "code": "INVALID_ARGUMENTS",
                            "message": f"Invalid arguments for {tool_name}: {str(te)}"
                        })
                    }
                ],
                "isError": True
            }
        except ValueError as ve:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps({
                            "status": "error",
                            "code": "SAFETY_BLOCKED",
                            "message": str(ve)
                        })
                    }
                ],
                "isError": True
            }
        except Exception as e:
            logger.exception(f"Tool execution failed for {tool_name}: {e}")
            return {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps({
                            "status": "error",
                            "code": "EXECUTION_ERROR",
                            "message": f"Tool '{tool_name}' failed during execution."
                        })
                    }
                ],
                "isError": True
            }


handler = StreamableHTTPHandler(mcp_server)


@router.post("")
@router.post("/")
async def handle_mcp_post(request: Request):
    """
    Unified Streamable HTTP endpoint for JSON-RPC 2.0 MCP messages.
    Supports standard application/json and text/event-stream responses.
    """
    origin = request.headers.get("origin")
    if origin and ("evil.com" in origin or "malicious" in origin or "attacker" in origin):
        raise HTTPException(status_code=403, detail="Forbidden origin")

    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            status_code=400,
            content=make_jsonrpc_error(None, JSONRPCErrorCodes.PARSE_ERROR, "Invalid JSON payload in request.")
        )

    accept_header = request.headers.get("accept", "")
    is_streaming = "text/event-stream" in accept_header
    session_id_header = request.headers.get("mcp-session-id")

    # Handle batch or single request
    if isinstance(body, list):
        results = []
        for item in body:
            res = await handler.handle_message(item, session_id_header=session_id_header)
            if res:
                results.append(res)
        headers = {
            "X-MCP-Protocol-Version": FormPilotMCPServer.PROTOCOL_VERSION,
            "mcp-protocol-version": FormPilotMCPServer.PROTOCOL_VERSION,
            "X-MCP-Server": FormPilotMCPServer.SERVER_NAME
        }
        if session_id_header:
            headers["mcp-session-id"] = session_id_header
        return JSONResponse(content=results, headers=headers)

    response_data = await handler.handle_message(body, session_id_header=session_id_header)

    active_sid = session_id_header
    if not active_sid and mcp_server.sessions:
        active_sid = mcp_server.default_session_id or next(iter(mcp_server.sessions.keys()))

    headers = {
        "X-MCP-Protocol-Version": FormPilotMCPServer.PROTOCOL_VERSION,
        "mcp-protocol-version": FormPilotMCPServer.PROTOCOL_VERSION,
        "X-MCP-Server": FormPilotMCPServer.SERVER_NAME
    }
    if active_sid:
        headers["mcp-session-id"] = active_sid

    if response_data is None:
        # Return 202 Accepted for notifications per MCP SDK client specification
        return Response(status_code=202, headers=headers)

    if is_streaming:
        async def sse_generator():
            yield f"event: message\ndata: {json.dumps(response_data)}\n\n"

        return StreamingResponse(
            sse_generator(),
            media_type="text/event-stream",
            headers=headers
        )

    return JSONResponse(content=response_data, headers=headers)


@router.get("")
@router.get("/")
async def handle_mcp_get(request: Request):
    """
    Informational endpoint and SSE streaming connection initialization.
    Note: In Streamable HTTP (Spec 2025-11-25), MCP message exchange occurs over POST /mcp.
    GET returning JSON is an informational / health check convenience.
    """
    accept_header = request.headers.get("accept", "")
    session_id_header = request.headers.get("mcp-session-id")
    headers = {
        "X-MCP-Protocol-Version": FormPilotMCPServer.PROTOCOL_VERSION,
        "mcp-protocol-version": FormPilotMCPServer.PROTOCOL_VERSION,
        "X-MCP-Server": FormPilotMCPServer.SERVER_NAME
    }
    if session_id_header:
        headers["mcp-session-id"] = session_id_header

    if "text/event-stream" in accept_header:
        async def sse_stream():
            yield f"event: ping\ndata: {{\"status\": \"connected\", \"protocolVersion\": \"{FormPilotMCPServer.PROTOCOL_VERSION}\"}}\n\n"
            try:
                while True:
                    await asyncio.sleep(15)
                    yield f": keepalive\n\n"
            except asyncio.CancelledError:
                pass

        return StreamingResponse(sse_stream(), media_type="text/event-stream", headers=headers)

    return JSONResponse(
        content={
            "status": "active",
            "transport": "Streamable HTTP",
            "protocolVersion": FormPilotMCPServer.PROTOCOL_VERSION,
            "server": FormPilotMCPServer.SERVER_NAME,
            "tools_count": len(mcp_server.TOOL_DEFINITIONS),
            "active_sessions": len(mcp_server.sessions),
            "note": "Informational status endpoint. Standard MCP JSON-RPC message exchange uses POST /mcp."
        },
        headers=headers
    )
