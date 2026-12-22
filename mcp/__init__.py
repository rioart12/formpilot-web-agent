"""FormPilot Model Context Protocol (MCP) Package."""
from mcp.server import FormPilotMCPServer
from mcp.streamable_http import router as mcp_router, mcp_server

__all__ = ["FormPilotMCPServer", "mcp_router", "mcp_server"]
