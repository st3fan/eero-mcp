import asyncio
import logging
import os
import secrets
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import TypedDict

from eero import EeroAuthenticationException, EeroClient, EeroException
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from starlette.applications import Starlette
from starlette.datastructures import Headers
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Mount, Route
from starlette.templating import Jinja2Templates
from starlette.types import ASGIApp, Receive, Scope, Send

# The SDK can log upstream error details. Only surface our own failure messages.
logging.getLogger("eero").propagate = False
logging.getLogger("eero").addHandler(logging.NullHandler())

mcp = FastMCP("Eero", stateless_http=True, json_response=True)
templates = Jinja2Templates(directory="templates")


def client() -> EeroClient:
    return EeroClient(cookie_file="data/session.json", use_keyring=False)


class Network(TypedDict):
    name: str
    status: str


def networks(data: object) -> list[Network]:
    if isinstance(data, dict):
        data = data.get("networks", data.get("data"))
        if isinstance(data, dict):
            data = data.get("data")
    if not isinstance(data, list):
        raise TypeError

    result: list[Network] = []
    for entry in data:
        if not isinstance(entry, dict) or not entry.keys() & {
            "name",
            "status",
            "url",
            "id",
        }:
            raise ValueError
        name, status = entry.get("name"), entry.get("status")
        if not isinstance(name, str | None) or not isinstance(status, str | None):
            raise TypeError
        result.append(
            Network(
                name=(name or "").strip() or "Unnamed network",
                status=(status or "").strip() or "unknown",
            )
        )
    return result


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_networks() -> list[Network]:
    """List Eero network names and reported statuses. Unknown does not mean offline."""
    try:
        # A pending browser login must never be used for a tool call.
        async with client() as eero:
            if eero.is_authenticated:
                response = await eero.get_networks()
                return networks(response["data"])
    except EeroAuthenticationException:
        pass
    except (EeroException, OSError, KeyError, TypeError, ValueError):
        raise ToolError(
            "Eero network information is unavailable. Try again later."
        ) from None
    raise ToolError("Ask the owner to sign in to Eero at /auth in a browser.")


class BearerAuth:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        token = os.getenv("MCP_TOKEN", "").strip()
        scheme, _, supplied = (
            Headers(scope=scope).get("authorization", "").partition(" ")
        )
        if (
            not token
            or scheme.lower() != "bearer"
            or not secrets.compare_digest(supplied.encode(), token.encode())
        ):
            await Response(status_code=401, headers={"WWW-Authenticate": "Bearer"})(
                scope, receive, send
            )
            return
        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(app: Starlette) -> AsyncGenerator[None]:
    async with mcp.session_manager.run(), client() as login:
        app.state.login = login
        app.state.lock = asyncio.Lock()
        app.state.pending = None
        yield


async def auth(request: Request) -> Response:
    state = request.app.state
    login: EeroClient = state.login

    def page(step: str, error: str | None = None) -> Response:
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"step": step, "error": error, "attempt": state.pending},
            headers={
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'",
            },
        )

    if request.method != "POST":
        return page("email")
    if request.headers.get("origin") != str(request.base_url).rstrip("/"):
        return Response(status_code=403)

    form = await request.form(max_files=0)
    step = "code" if "code" in form else "email"
    async with state.lock:
        try:
            if step == "email":
                email = str(form.get("email", "")).strip()
                if "@" in email and await login.login(email):
                    state.pending = secrets.token_urlsafe()
                    return page("code")
            elif not state.pending or form.get("attempt") != state.pending:
                return page("email", "This sign-in has expired. Request a new code.")
            elif (code := str(form["code"]).strip()) and await login.verify(code):
                state.pending = None
                if not login.credentials_persisted:
                    return page(
                        "email", "Could not save the session. Check the data volume."
                    )
                return page("done")
        except EeroAuthenticationException:
            pass
        except (EeroException, OSError):
            return page(step, "Could not complete sign-in. Please try again later.")
        field = "code" if step == "code" else "email address"
        return page(step, f"Check your {field} and try again.")


app = Starlette(
    routes=[
        Route("/auth", auth, methods=["GET", "POST"]),
        Mount("/", app=BearerAuth(mcp.streamable_http_app())),
    ],
    middleware=[
        Middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    ],
    lifespan=lifespan,
)
