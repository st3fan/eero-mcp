import json
import logging
import re
import secrets
from datetime import UTC, datetime
from time import perf_counter

from mcp import types
from mcp.server.fastmcp import FastMCP
from starlette.types import ASGIApp, Message, Receive, Scope, Send

ROUTES = {"/auth", "/mcp", "/.well-known/oauth-protected-resource/mcp"}
TIME_FILTERS = {"start", "end", "start_time", "end_time", "timestamp"}
IDENTIFIERS = {
    "network_id",
    "device_id",
    "profile_id",
    "subnet_id",
    "eero_id",
    "device_mac",
    "eero_serial",
    "serial",
}


def safe_arguments(
    arguments: dict[str, object], properties: dict[str, object]
) -> dict[str, object]:
    safe: dict[str, object] = {}
    for name in properties.keys() & arguments.keys():
        value = arguments[name]
        if name in IDENTIFIERS:
            safe[name] = "[masked]"
        elif name in {"limit", "page_size"}:
            if type(value) is int and 0 < value <= 1_000_000:
                safe[name] = value
        elif name == "cadence" and value in ("hourly", "daily"):
            safe[name] = value
        elif (
            name in TIME_FILTERS
            and isinstance(value, str)
            and re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:[T ][0-9Z:+.-]{5,24})?", value
            )
        ):
            try:
                datetime.fromisoformat(value)
            except ValueError:
                continue
            safe[name] = value
    return safe


def log_mcp_dispatch(mcp: FastMCP) -> None:
    # Wrap the SDK's parsed handlers so the outcome includes its output validation.
    server = mcp._mcp_server
    call = server.request_handlers[types.CallToolRequest]
    discover = server.request_handlers[types.ListToolsRequest]

    async def call_tool(req: types.CallToolRequest) -> types.ServerResult:
        response = await call(req)
        request = server.request_context.request
        tool = mcp._tool_manager.get_tool(req.params.name)
        if request and tool and isinstance(response.root, types.CallToolResult):
            request.state.access.update(
                mcp_method="tools/call",
                tool=tool.name,
                arguments=safe_arguments(
                    req.params.arguments or {}, tool.parameters["properties"]
                ),
                outcome="error" if response.root.isError else "success",
            )
        return response

    async def list_tools(req: types.ListToolsRequest | None) -> types.ServerResult:
        # The SDK also calls this with None to populate its internal tool cache.
        if req is not None and (request := server.request_context.request):
            request.state.access["mcp_method"] = "tools/list"
        return await discover(req)

    server.request_handlers[types.CallToolRequest] = call_tool
    server.request_handlers[types.ListToolsRequest] = list_tools


class AccessLog:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = perf_counter()
        method = scope["method"]
        record: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "request_id": secrets.token_hex(12),
            "method": method
            if method in {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
            else "other",
            "path": scope["path"] if scope["path"] in ROUTES else "unmatched",
            "status": 500,
        }
        scope.setdefault("state", {})["access"] = record

        async def send_status(message: Message) -> None:
            if message["type"] == "http.response.start":
                record["status"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_status)
        finally:
            record["duration_ms"] = round((perf_counter() - start) * 1000, 2)
            print(json.dumps(record, separators=(",", ":")), flush=True)


def configure_logging() -> None:
    # SDK diagnostics can include raw tool names, headers and upstream errors.
    for name in ("eero", "mcp", "python_multipart"):
        logger = logging.getLogger(name)
        logger.propagate = False
        logger.addHandler(logging.NullHandler())
    logging.getLogger("uvicorn.access").disabled = True
    # Keep startup diagnostics, but don't print tracebacks for individual requests.
    logging.getLogger("uvicorn.error").addFilter(
        lambda record: not str(record.msg).startswith("Exception in ASGI application")
    )
