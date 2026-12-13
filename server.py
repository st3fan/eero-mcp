import asyncio
import os
import re
import secrets
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal

from eero import (
    EeroAuthenticationException,
    EeroClient,
    EeroException,
    redact_sensitive,
)
from eero.logging import DEFAULT_SENSITIVE_PATTERNS
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import HTTPConnection, Request
from starlette.responses import Response
from starlette.routing import Mount, Route
from starlette.templating import Jinja2Templates
from starlette.types import ASGIApp, Receive, Scope, Send

from access_log import AccessLog, configure_logging, log_mcp_dispatch
from oauth import configured_oauth

configure_logging()
oauth = configured_oauth()
mcp = FastMCP(
    "Eero",
    stateless_http=True,
    json_response=True,
    auth=oauth.settings if oauth else None,
    token_verifier=oauth,
    # The SDK couples Host and Origin checks. BearerAuth checks Origin separately.
    transport_security=oauth.transport
    if oauth
    else TransportSecuritySettings(enable_dns_rebinding_protection=False),
)
templates = Jinja2Templates(directory="templates")


def client() -> EeroClient:
    return EeroClient(cookie_file="data/session.json", use_keyring=False)


def result(
    response: dict[str, object], *, extra_patterns: frozenset[str] = frozenset()
) -> dict[str, object]:
    if not isinstance(response.get("data"), (dict, list)) or response["data"] == {}:
        raise ValueError
    if extra_patterns:
        response = {
            **response,
            "data": redact_sensitive(
                response["data"], patterns=extra_patterns, visible_chars=0
            ),
        }
    return redact_sensitive(
        response,
        patterns=DEFAULT_SENSITIVE_PATTERNS
        | {
            "otp",
            "passcode",
            "passphrase",
            "verification_code",
            "psk",
            "dataset",
            "data_set",
            "tlv",
            "joiner",
            "network_material",
            "qr_code",
            "qrcode",
            "wifi_code",
            "setup_code",
            "commissioning",
            "pairing_code",
            "invite_url",
            "invite_code",
            "payment",
            "billing",
            "credit_card",
            "card_number",
            "recovery_code",
        },
        visible_chars=0,
    )


@asynccontextmanager
async def authenticated_client() -> AsyncGenerator[EeroClient]:
    try:
        # A pending browser login must never be used for a tool call.
        async with client() as eero:
            if eero.is_authenticated:
                yield eero
                return
    except EeroAuthenticationException:
        pass
    except (EeroException, OSError, KeyError, TypeError, ValueError):
        raise ToolError(
            "Eero network information is unavailable. Try again later."
        ) from None
    raise ToolError(
        "Ask the owner to check /auth in a browser. If it already shows connected, "
        "follow the local session recovery steps in the README."
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_networks() -> dict[str, object]:
    """List Eero networks. An error does not imply an outage. Use get_eeros to check individual nodes."""
    async with authenticated_client() as eero:
        return result(await eero.get_networks())


def validate_network_id(network_id: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", network_id):
        raise ToolError("Provide a bare network ID from get_networks.")


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_eeros(network_id: str) -> dict[str, object]:
    """List mesh nodes using the network ID or final URL segment from get_networks. Missing status does not mean offline."""
    validate_network_id(network_id)
    async with authenticated_client() as eero:
        return result(await eero.get_eeros(network_id=network_id))


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_devices(network_id: str) -> dict[str, object]:
    """List clients using the network ID or final URL segment from get_networks. The SDK masks the mac field. Missing status does not mean offline."""
    validate_network_id(network_id)
    async with authenticated_client() as eero:
        return result(await eero.get_devices(network_id=network_id))


def validate_device(network_id: str, device_id: str) -> None:
    validate_network_id(network_id)
    if not re.fullmatch(
        r"[0-9a-f]{2}([:-]?)(?:[0-9a-f]{2}\1){4}[0-9a-f]{2}", device_id, re.IGNORECASE
    ):
        raise ToolError(
            "Ask the owner for the device's MAC address on this network. The SDK masks it in get_devices."
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_device(network_id: str, device_id: str) -> dict[str, object]:
    """Read client details using the bare network ID and an owner-supplied MAC address as device_id."""
    validate_device(network_id, device_id)
    async with authenticated_client() as eero:
        return result(await eero.get_device(network_id=network_id, device_id=device_id))


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_device_labels(network_id: str, device_id: str) -> dict[str, object]:
    """Read hardware and manufacturer labels using the bare network ID and an owner-supplied MAC address as device_id."""
    validate_device(network_id, device_id)
    async with authenticated_client() as eero:
        return result(
            await eero.get_device_labels(network_id=network_id, device_id=device_id)
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_device_priority(network_id: str, device_id: str) -> dict[str, object]:
    """Check priority using the bare network ID and an owner-supplied MAC address as device_id. Missing priority means unknown."""
    validate_device(network_id, device_id)
    async with authenticated_client() as eero:
        return result(
            await eero.get_device_priority(network_id=network_id, device_id=device_id)
        )


def network_read(
    name: str,
    description: str,
    read: Callable[[EeroClient, str], Awaitable[dict[str, object]]],
) -> None:
    @mcp.tool(
        name=name,
        description=description,
        annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False),
    )
    async def tool(network_id: str) -> dict[str, object]:
        validate_network_id(network_id)
        async with authenticated_client() as eero:
            return result(await read(eero, network_id))


network_read(
    "get_network",
    "Read the full network record using a bare network ID from get_networks.",
    lambda e, n: e.get_network(network_id=n),
)
network_read(
    "get_guest_network",
    "Check guest network settings without revealing the Wi-Fi password.",
    lambda e, n: e.get_guest_network(network_id=n),
)
network_read(
    "get_premium_status",
    "Check network premium subscription status.",
    lambda e, n: e.get_premium_status(network_id=n),
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_speed_tests(
    network_id: str,
    limit: int | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
) -> dict[str, object]:
    """Read past speed tests with optional time bounds. Never starts a test."""
    validate_network_id(network_id)
    if limit is not None and limit < 1:
        raise ToolError("Provide a positive result limit.")
    async with authenticated_client() as eero:
        return result(
            await eero.get_speed_tests(
                network_id=network_id,
                limit=limit,
                start_time=start_time,
                end_time=end_time,
            )
        )


def validate_id(value: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ToolError("Provide a bare identifier, not a URL or masked value.")


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_connections(network_id: str, eero_id: str) -> dict[str, object]:
    """List connections for one mesh node using its bare eero_id."""
    validate_network_id(network_id)
    validate_id(eero_id)
    async with authenticated_client() as eero:
        return result(
            await eero.get_connections(network_id=network_id, eero_id=eero_id)
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_eero(network_id: str, eero_id: str) -> dict[str, object]:
    """Read one mesh node using its bare eero_id from get_eeros."""
    validate_network_id(network_id)
    validate_id(eero_id)
    async with authenticated_client() as eero:
        return result(await eero.get_eero(network_id=network_id, eero_id=eero_id))


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_eero_support(eero_serial: str) -> dict[str, object]:
    """Read support information by owner-supplied node serial. May be unavailable."""
    validate_id(eero_serial)
    async with authenticated_client() as eero:
        return result(await eero.get_eero_support(eero_serial=eero_serial))


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_led_status(network_id: str, eero_id: str) -> dict[str, object]:
    """Check the status light for one node by bare eero_id."""
    validate_network_id(network_id)
    validate_id(eero_id)
    async with authenticated_client() as eero:
        return result(await eero.get_led_status(network_id=network_id, eero_id=eero_id))


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_nightlight(network_id: str, eero_id: str) -> dict[str, object]:
    """Read nightlight settings for a supported Beacon by bare eero_id."""
    validate_network_id(network_id)
    validate_id(eero_id)
    async with authenticated_client() as eero:
        return result(await eero.get_nightlight(network_id=network_id, eero_id=eero_id))


network_read(
    "get_diagnostics",
    "Read existing diagnostics without running a check. Results may be stale.",
    lambda e, n: e.get_diagnostics(network_id=n),
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_app_events(
    network_id: str, page_size: int | None = None, timestamp: str | None = None
) -> dict[str, object]:
    """Read app events with an optional timestamp cursor and page size."""
    validate_network_id(network_id)
    if page_size is not None and page_size < 1:
        raise ToolError("Provide a positive page size.")
    async with authenticated_client() as eero:
        return result(
            await eero.get_app_events(
                network_id=network_id, page_size=page_size, timestamp=timestamp
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_channel_utilization(
    network_id: str,
    start: str,
    end: str,
    busy_threshold: int | None = None,
    eero_id: int | None = None,
    band: Literal[
        "band_2_4GHz", "band_5GHz_low", "band_5GHz_high", "band_5GHz_full", "band_6GHz"
    ]
    | None = None,
    granularity: int | None = None,
    gap_data_placeholder: int | None = None,
) -> dict[str, object]:
    """Read channel utilization between start and end, optionally by band or numeric node ID."""
    validate_network_id(network_id)
    async with authenticated_client() as eero:
        return result(
            await eero.get_channel_utilization(
                network_id=network_id,
                start=start,
                end=end,
                busy_threshold=busy_threshold,
                eero_id=eero_id,
                band=band,
                granularity=granularity,
                gap_data_placeholder=gap_data_placeholder,
            )
        )


network_read(
    "get_network_scan",
    "Read the last network scan without starting a scan.",
    lambda e, n: e.get_network_scan(network_id=n),
)


network_read(
    "get_updates",
    "Read firmware update information. Missing availability does not mean up to date.",
    lambda e, n: e.get_updates(network_id=n),
)


network_read(
    "get_support",
    "Read network support contacts without opening a ticket.",
    lambda e, n: e.get_support(network_id=n),
)


network_read(
    "get_ac_compat",
    "Read reported AC compatibility information, if available.",
    lambda e, n: e.get_ac_compat(network_id=n),
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_ouicheck(network_id: str, serial: str, version: str) -> dict[str, object]:
    """Read the OUI check for an owner-supplied hardware serial and version."""
    validate_network_id(network_id)
    validate_id(serial)
    if not re.fullmatch(r"[a-zA-Z0-9_.+-]+", version):
        raise ToolError("Supply a hardware or firmware version.")
    async with authenticated_client() as eero:
        return result(
            await eero.get_ouicheck(
                network_id=network_id, serial=serial, version=version
            )
        )


Cadence = Literal["daily", "hourly"]


def validate_window(start: str, end: str) -> None:
    try:
        if datetime.fromisoformat(start) < datetime.fromisoformat(end):
            return
    except (ValueError, TypeError):
        pass
    raise ToolError(
        "Use ISO 8601 timestamps with start before end and consistent time zones."
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_data_usage(
    network_id: str, start: str, end: str, cadence: Cadence, timezone: str | None = None
) -> dict[str, object]:
    """Read network data usage. Use ISO 8601 start and end."""
    validate_network_id(network_id)
    validate_window(start, end)
    async with authenticated_client() as eero:
        return result(
            await eero.get_data_usage(
                network_id=network_id,
                start=start,
                end=end,
                cadence=cadence,
                timezone=timezone,
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_data_usage_breakdown(
    network_id: str,
    start: str,
    end: str,
    cadence: Cadence | None = None,
    timezone: str | None = None,
) -> dict[str, object]:
    """Read the network usage breakdown. Use ISO 8601 start and end."""
    validate_network_id(network_id)
    validate_window(start, end)
    async with authenticated_client() as eero:
        return result(
            await eero.get_data_usage_breakdown(
                network_id=network_id,
                start=start,
                end=end,
                cadence=cadence,
                timezone=timezone,
            )
        )


network_read(
    "get_data_usage_report_settings",
    "Read data usage reporting preferences.",
    lambda e, n: e.get_data_usage_report_settings(network_id=n),
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_device_data_usage(
    network_id: str,
    device_mac: str,
    start: str,
    end: str,
    cadence: Cadence,
    timezone: str | None = None,
) -> dict[str, object]:
    """Read usage for one client by owner-supplied MAC address. Use ISO 8601 start and end."""
    validate_device(network_id, device_mac)
    validate_window(start, end)
    async with authenticated_client() as eero:
        return result(
            await eero.get_device_data_usage(
                network_id=network_id,
                device_mac=device_mac,
                start=start,
                end=end,
                cadence=cadence,
                timezone=timezone,
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_devices_data_usage(
    network_id: str,
    start: str,
    end: str,
    cadence: Cadence | None = None,
    timezone: str | None = None,
    profile_id: str | None = None,
) -> dict[str, object]:
    """Compare client usage, optionally within a profile. Use ISO 8601 start and end."""
    validate_network_id(network_id)
    validate_window(start, end)
    if profile_id is not None:
        validate_id(profile_id)
    async with authenticated_client() as eero:
        return result(
            await eero.get_devices_data_usage(
                network_id=network_id,
                start=start,
                end=end,
                cadence=cadence,
                timezone=timezone,
                profile_id=profile_id,
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_eero_data_usage(
    network_id: str,
    eero_id: str,
    start: str,
    end: str,
    cadence: Cadence,
    timezone: str | None = None,
) -> dict[str, object]:
    """Read usage for a single mesh node by bare eero_id. Use ISO 8601 start and end."""
    validate_network_id(network_id)
    validate_id(eero_id)
    validate_window(start, end)
    async with authenticated_client() as eero:
        return result(
            await eero.get_eero_data_usage(
                network_id=network_id,
                eero_id=eero_id,
                start=start,
                end=end,
                cadence=cadence,
                timezone=timezone,
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_eeros_data_usage(
    network_id: str, start: str, end: str, cadence: Cadence, timezone: str | None = None
) -> dict[str, object]:
    """Compare data usage across mesh nodes. Use ISO 8601 start and end."""
    validate_network_id(network_id)
    validate_window(start, end)
    async with authenticated_client() as eero:
        return result(
            await eero.get_eeros_data_usage(
                network_id=network_id,
                start=start,
                end=end,
                cadence=cadence,
                timezone=timezone,
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_eeros_data_usage_summary(
    network_id: str, start: str, end: str, cadence: Cadence, timezone: str | None = None
) -> dict[str, object]:
    """Read the usage summary for mesh nodes. Use ISO 8601 start and end."""
    validate_network_id(network_id)
    validate_window(start, end)
    async with authenticated_client() as eero:
        return result(
            await eero.get_eeros_data_usage_summary(
                network_id=network_id,
                start=start,
                end=end,
                cadence=cadence,
                timezone=timezone,
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_profile_data_usage(
    network_id: str,
    profile_id: str,
    start: str,
    end: str,
    cadence: Cadence,
    timezone: str | None = None,
) -> dict[str, object]:
    """Read usage for one profile by bare profile_id. Use ISO 8601 start and end."""
    validate_network_id(network_id)
    validate_id(profile_id)
    validate_window(start, end)
    async with authenticated_client() as eero:
        return result(
            await eero.get_profile_data_usage(
                network_id=network_id,
                profile_id=profile_id,
                start=start,
                end=end,
                cadence=cadence,
                timezone=timezone,
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_unprofiled_data_usage_summary(
    network_id: str, start: str, end: str, cadence: Cadence, timezone: str | None = None
) -> dict[str, object]:
    """Read total usage for clients without a profile. Use ISO 8601 start and end."""
    validate_network_id(network_id)
    validate_window(start, end)
    async with authenticated_client() as eero:
        return result(
            await eero.get_unprofiled_data_usage_summary(
                network_id=network_id,
                start=start,
                end=end,
                cadence=cadence,
                timezone=timezone,
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_unprofiled_devices_data_usage(
    network_id: str,
    start: str,
    end: str,
    cadence: Cadence | None = None,
    timezone: str | None = None,
) -> dict[str, object]:
    """Compare usage by clients without a profile. Use ISO 8601 start and end."""
    validate_network_id(network_id)
    validate_window(start, end)
    async with authenticated_client() as eero:
        return result(
            await eero.get_unprofiled_devices_data_usage(
                network_id=network_id,
                start=start,
                end=end,
                cadence=cadence,
                timezone=timezone,
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_transfer_stats(
    network_id: str, device_id: str | None = None
) -> dict[str, object]:
    """Read network transfer statistics. Supply the owner's MAC address as device_id for just one client."""
    if device_id is None:
        validate_network_id(network_id)
    else:
        validate_device(network_id, device_id)
    async with authenticated_client() as eero:
        return result(
            await eero.get_transfer_stats(network_id=network_id, device_id=device_id)
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_device_insights(
    network_id: str,
    device_id: str,
    start: str,
    end: str,
    cadence: Cadence,
    insight_type: str,
) -> dict[str, object]:
    """Read insights for a client by owner-supplied MAC address. Use ISO 8601 start and end. For insight_type try blocked, adblock or inspected."""
    validate_device(network_id, device_id)
    validate_window(start, end)
    validate_id(insight_type)
    async with authenticated_client() as eero:
        return result(
            await eero.get_device_insights(
                network_id=network_id,
                device_id=device_id,
                start=start,
                end=end,
                cadence=cadence,
                insight_type=insight_type,
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_devices_insights(
    network_id: str, start: str, end: str, cadence: Cadence, insight_type: str
) -> dict[str, object]:
    """Compare insights across clients. Use ISO 8601 start and end. For insight_type try blocked, adblock or inspected."""
    validate_network_id(network_id)
    validate_window(start, end)
    validate_id(insight_type)
    async with authenticated_client() as eero:
        return result(
            await eero.get_devices_insights(
                network_id=network_id,
                start=start,
                end=end,
                cadence=cadence,
                insight_type=insight_type,
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_insights(
    network_id: str, start: str, end: str, insight_type: str, cadence: Cadence = "daily"
) -> dict[str, object]:
    """Read network insights. Use ISO 8601 start and end. For insight_type try blocked, adblock or inspected."""
    validate_network_id(network_id)
    validate_window(start, end)
    validate_id(insight_type)
    async with authenticated_client() as eero:
        return result(
            await eero.get_insights(
                network_id=network_id,
                start=start,
                end=end,
                insight_type=insight_type,
                cadence=cadence,
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_profile_devices_insights(
    network_id: str,
    profile_id: str,
    start: str,
    end: str,
    cadence: Cadence,
    insight_type: str,
) -> dict[str, object]:
    """Compare insights for clients within one profile. Use ISO 8601 start and end. For insight_type try blocked, adblock or inspected."""
    validate_network_id(network_id)
    validate_id(profile_id)
    validate_window(start, end)
    validate_id(insight_type)
    async with authenticated_client() as eero:
        return result(
            await eero.get_profile_devices_insights(
                network_id=network_id,
                profile_id=profile_id,
                start=start,
                end=end,
                cadence=cadence,
                insight_type=insight_type,
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_profile_insights(
    network_id: str,
    profile_id: str,
    start: str,
    end: str,
    cadence: Cadence,
    insight_type: str,
) -> dict[str, object]:
    """Read insights for one profile. Use ISO 8601 start and end. For insight_type try blocked, adblock or inspected."""
    validate_network_id(network_id)
    validate_id(profile_id)
    validate_window(start, end)
    validate_id(insight_type)
    async with authenticated_client() as eero:
        return result(
            await eero.get_profile_insights(
                network_id=network_id,
                profile_id=profile_id,
                start=start,
                end=end,
                cadence=cadence,
                insight_type=insight_type,
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_profiles_insights(
    network_id: str, start: str, end: str, cadence: Cadence, insight_type: str
) -> dict[str, object]:
    """Compare insights across profiles. Use ISO 8601 start and end. For insight_type try blocked, adblock or inspected."""
    validate_network_id(network_id)
    validate_window(start, end)
    validate_id(insight_type)
    async with authenticated_client() as eero:
        return result(
            await eero.get_profiles_insights(
                network_id=network_id,
                start=start,
                end=end,
                cadence=cadence,
                insight_type=insight_type,
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_notification_history(
    network_id: str, timestamp: str | None = None
) -> dict[str, object]:
    """Read alert history with an optional timestamp cursor. Leaves alerts unread."""
    validate_network_id(network_id)
    async with authenticated_client() as eero:
        return result(
            await eero.get_notification_history(
                network_id=network_id, timestamp=timestamp
            ),
            extra_patterns=frozenset(
                {"message", "body", "text", "title", "link", "url", "code"}
            ),
        )


network_read(
    "get_notification_settings",
    "Check which notifications are enabled.",
    lambda e, n: e.get_notification_settings(network_id=n),
)
network_read(
    "has_unread_notifications",
    "Check for unread notifications without marking them read.",
    lambda e, n: e.has_unread_notifications(network_id=n),
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_profile(network_id: str, profile_id: str) -> dict[str, object]:
    """Read a household profile by bare profile_id, not name."""
    validate_network_id(network_id)
    validate_id(profile_id)
    async with authenticated_client() as eero:
        return result(
            await eero.get_profile(network_id=network_id, profile_id=profile_id)
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_profile_devices(network_id: str, profile_id: str) -> dict[str, object]:
    """List devices assigned to one bare profile_id."""
    validate_network_id(network_id)
    validate_id(profile_id)
    async with authenticated_client() as eero:
        return result(
            await eero.get_profile_devices(network_id=network_id, profile_id=profile_id)
        )


network_read(
    "get_profiles",
    "List household profiles for this network. Names may repeat.",
    lambda e, n: e.get_profiles(network_id=n),
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_schedules(network_id: str, profile_id: str) -> dict[str, object]:
    """Read scheduled pauses for a profile, including disabled periods."""
    validate_network_id(network_id)
    validate_id(profile_id)
    async with authenticated_client() as eero:
        return result(
            await eero.get_schedules(network_id=network_id, profile_id=profile_id)
        )


network_read(
    "get_blacklist",
    "List blocked clients. Offline and paused clients need not be blocked.",
    lambda e, n: e.get_blacklist(network_id=n),
)


network_read(
    "get_advanced_content_filter",
    "Read advanced content filtering for the network.",
    lambda e, n: e.get_advanced_content_filter(network_id=n),
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_dns_policy_applications(
    network_id: str, profile_id: str
) -> dict[str, object]:
    """List application rules for one profile by bare profile_id."""
    validate_network_id(network_id)
    validate_id(profile_id)
    async with authenticated_client() as eero:
        return result(
            await eero.get_dns_policy_applications(
                network_id=network_id, profile_id=profile_id
            )
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_profile_dns_policies(
    network_id: str, profile_id: str
) -> dict[str, object]:
    """Read DNS filtering policies for one profile by bare profile_id."""
    validate_network_id(network_id)
    validate_id(profile_id)
    async with authenticated_client() as eero:
        return result(
            await eero.get_profile_dns_policies(
                network_id=network_id, profile_id=profile_id
            )
        )


network_read(
    "get_power_saving_schedules",
    "Read power-saving schedules, not current power state.",
    lambda e, n: e.get_power_saving_schedules(network_id=n),
)


ACCOUNT_FIELDS = frozenset(
    {
        "contact",
        "address",
        "invite",
        "mobile",
        "mfa",
        "verification",
        "card",
        "receipt",
        "invoice",
        "stripe",
    }
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_account() -> dict[str, object]:
    """Read the signed-in account record with sensitive fields masked."""
    async with authenticated_client() as eero:
        return result(await eero.get_account(), extra_patterns=ACCOUNT_FIELDS)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_sms_countries() -> dict[str, object]:
    """List supported SMS countries without sending a message."""
    async with authenticated_client() as eero:
        return result(await eero.get_sms_countries())


INVITATION_FIELDS = frozenset(
    {
        "url",
        "link",
        "code",
        "redeem",
        "ticket",
        "hash",
        "pin",
        "nonce",
        "invite_id",
        "redemption",
        "href",
        "contact",
        "mobile",
    }
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_invites(network_id: str) -> dict[str, object]:
    """List pending invitations without redemption details. Some accounts deny this read."""
    validate_network_id(network_id)
    async with authenticated_client() as eero:
        return result(
            await eero.get_invites(network_id=network_id),
            extra_patterns=INVITATION_FIELDS,
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_members(network_id: str) -> dict[str, object]:
    """List current network members and their reported roles."""
    validate_network_id(network_id)
    async with authenticated_client() as eero:
        return result(
            await eero.get_members(network_id=network_id),
            extra_patterns=INVITATION_FIELDS,
        )


network_read(
    "get_permissions",
    "Read the signed-in account's permissions for one network.",
    lambda e, n: e.get_permissions(network_id=n),
)


network_read(
    "get_entitlement_features",
    "Read features the network is entitled to use.",
    lambda e, n: e.get_entitlement_features(network_id=n),
)
network_read(
    "get_model_capabilities",
    "Check capabilities of hardware models on this network.",
    lambda e, n: e.get_model_capabilities(network_id=n),
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_premium_customer() -> dict[str, object]:
    """Read the signed-in account's premium customer record."""
    async with authenticated_client() as eero:
        return result(await eero.get_premium_customer(), extra_patterns=ACCOUNT_FIELDS)


network_read(
    "get_upsell_features",
    "List network upgrade offers. Offers do not indicate active subscriptions.",
    lambda e, n: e.get_upsell_features(network_id=n),
)


network_read(
    "get_backup_internet",
    "Read backup internet configuration.",
    lambda e, n: e.get_backup_internet(network_id=n),
)
network_read(
    "get_cellular_backup_events",
    "Read cellular failover history on supported networks.",
    lambda e, n: e.get_cellular_backup_events(network_id=n),
)
network_read(
    "get_cellular_backup_usage",
    "Read reported cellular backup usage.",
    lambda e, n: e.get_cellular_backup_usage(network_id=n),
)


network_read(
    "discover_backup_ssids",
    "Read existing backup Wi-Fi discovery results without starting discovery.",
    lambda e, n: e.discover_backup_ssids(network_id=n),
)
network_read(
    "list_backup_access_points",
    "List saved fallback access points with sensitive fields masked.",
    lambda e, n: e.list_backup_access_points(network_id=n),
)


network_read(
    "get_multistaticip",
    "Read WAN multi-static-IP configuration where available.",
    lambda e, n: e.get_multistaticip(network_id=n),
)


network_read(
    "get_routing",
    "Read routing information without testing connectivity.",
    lambda e, n: e.get_routing(network_id=n),
)


network_read(
    "get_reservations",
    "List DHCP address reservations, which need not be active leases.",
    lambda e, n: e.get_reservations(network_id=n),
)


network_read(
    "get_forwards",
    "List configured port forwards. This does not check reachability.",
    lambda e, n: e.get_forwards(network_id=n),
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_subnet_content_filters(
    network_id: str, subnet_id: str
) -> dict[str, object]:
    """Read content filters for one bare subnet_id from get_subnets_config."""
    validate_network_id(network_id)
    validate_id(subnet_id)
    async with authenticated_client() as eero:
        return result(
            await eero.get_subnet_content_filters(
                network_id=network_id, subnet_id=subnet_id
            )
        )


network_read(
    "get_subnets_config",
    "Read subnet configuration for this network.",
    lambda e, n: e.get_subnets_config(network_id=n),
)


network_read(
    "get_dns_settings",
    "Read the network record for DNS resolver mode and caching. Saved servers may be inactive.",
    lambda e, n: e.get_dns_settings(network_id=n),
)


network_read(
    "get_fast_transition",
    "Read fast transition (802.11r) status.",
    lambda e, n: e.get_fast_transition(network_id=n),
)
network_read(
    "get_security_settings",
    "Read the network record for security settings. Missing flags are unknown.",
    lambda e, n: e.get_security_settings(network_id=n),
)


network_read(
    "get_sqm_settings",
    "Read the network record for Smart Queue Management (sqm). Missing does not mean disabled.",
    lambda e, n: e.get_sqm_settings(network_id=n),
)


network_read(
    "get_thread",
    "Read Thread smart-home status with commissioning data masked.",
    lambda e, n: e.get_thread(network_id=n),
)


network_read(
    "get_wpa3_per_band",
    "Read WPA3 modes by Wi-Fi band. Missing bands have unknown status.",
    lambda e, n: e.get_wpa3_per_band(network_id=n),
)


class BearerAuth:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        token = os.getenv("MCP_TOKEN", "").strip()
        request = HTTPConnection(scope)
        scheme, _, supplied = request.headers.get("authorization", "").partition(" ")
        if (
            not token
            or scheme.lower() != "bearer"
            or not secrets.compare_digest(supplied.encode(), token.encode())
        ):
            await Response(status_code=401, headers={"WWW-Authenticate": "Bearer"})(
                scope, receive, send
            )
            return
        origin = request.headers.get("origin")
        if origin is not None and origin != str(request.base_url).rstrip("/"):
            await Response(status_code=403)(scope, receive, send)
            return
        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(app: Starlette) -> AsyncGenerator[None]:
    async with mcp.session_manager.run(), client() as login:
        app.state.login = login
        # Only startup loads a saved session. During setup even a pending OTP has a token.
        app.state.connected = login.is_authenticated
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
        return page("done" if state.connected else "email")
    if state.connected or request.headers.get("origin") != str(request.base_url).rstrip(
        "/"
    ):
        return Response(status_code=403)

    form = await request.form(max_files=0)
    step = "code" if "code" in form else "email"
    async with state.lock:
        if state.connected:
            return Response(status_code=403)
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
                state.connected = True
                return page("done")
        except EeroAuthenticationException:
            pass
        except (EeroException, OSError):
            return page(step, "Could not complete sign-in. Please try again later.")
        field = "code" if step == "code" else "email address"
        return page(step, f"Check your {field} and try again.")


log_mcp_dispatch(mcp)
transport = mcp.streamable_http_app()
app = Starlette(
    routes=[
        Route("/auth", auth, methods=["GET", "POST"]),
        Mount(
            "/",
            app=TrustedHostMiddleware(transport, allowed_hosts=[oauth.host])
            if oauth
            else BearerAuth(transport),
        ),
    ],
    middleware=[Middleware(AccessLog)],
    lifespan=lifespan,
)
