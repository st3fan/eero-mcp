import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from eero import EeroAuthenticationException, EeroNetworkException
from starlette.testclient import TestClient

from server import app


@pytest.fixture(scope="module")
def http() -> Iterator[TestClient]:
    with (
        patch("server.client"),
        TestClient(app, base_url="http://localhost:8000") as session,
    ):
        yield session


@pytest.fixture
def eero(monkeypatch: pytest.MonkeyPatch) -> Iterator[AsyncMock]:
    monkeypatch.setenv("MCP_TOKEN", "test")
    with patch("server.client") as client:
        mock = AsyncMock(is_authenticated=True)
        client.return_value.__aenter__.return_value = mock
        yield mock


def test_requires_token(http: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MCP_TOKEN", raising=False)
    headers = {"Authorization": "Bearer test"}
    assert http.post("/mcp", headers=headers).status_code == 401
    monkeypatch.setenv("MCP_TOKEN", "")
    assert http.post("/mcp", headers=headers).status_code == 401
    monkeypatch.setenv("MCP_TOKEN", "correct")
    for method in ("POST", "GET", "DELETE"):
        assert http.request(method, "/mcp").status_code == 401
        assert http.request(method, "/mcp", headers=headers).status_code == 401


def test_bearer_behind_proxy(http: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MCP_TOKEN", "test")
    origin = "https://mesh.example.org:8443"
    url = origin + "/mcp"
    headers = {
        "Authorization": "Bearer test",
        "Accept": "application/json, text/event-stream",
    }
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    assert http.post(url, headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert http.post(url, headers=headers, json=body).json()["result"]["tools"]
    headers["Origin"] = origin
    assert http.post(url, headers=headers, json=body).status_code == 200
    headers["Origin"] = "https://mesh.example.org"
    assert http.post(url, headers=headers, json=body).status_code == 403


def rpc(http: TestClient, method: str, **params: object) -> dict[str, Any]:
    response = http.post(
        "/mcp",
        headers={
            "Authorization": "Bearer test",
            "Accept": "application/json, text/event-stream",
        },
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
    )
    assert response.status_code == 200
    return response.json()["result"]


DEVICE_READS = ("get_device", "get_device_labels", "get_device_priority")
NETWORK = {"network_id": "home-42"}
WINDOW = {
    **NETWORK,
    "start": "2026-04-01T01:00:00Z",
    "end": "2026-04-04T03:00:00Z",
    "cadence": "hourly",
}
READS: dict[str, dict[str, object]] = {
    "get_network": NETWORK,
    "get_guest_network": NETWORK,
    "get_premium_status": NETWORK,
    "get_speed_tests": {
        **NETWORK,
        "limit": 2,
        "start_time": "2026-05-01T00:00:00Z",
        "end_time": "2026-05-03T00:00:00Z",
    },
    "get_connections": {**NETWORK, "eero_id": "node-2"},
    "get_eero": {**NETWORK, "eero_id": "node-2"},
    "get_eero_support": {"eero_serial": "ABC123"},
    "get_led_status": {**NETWORK, "eero_id": "node-2"},
    "get_nightlight": {**NETWORK, "eero_id": "node-2"},
    "get_diagnostics": NETWORK,
    "get_app_events": {**NETWORK, "page_size": 25, "timestamp": "2026-04-01T01:30:00Z"},
    "get_channel_utilization": {
        **NETWORK,
        "start": "2026-04-01T01:00:00Z",
        "end": "2026-04-04T03:00:00Z",
        "busy_threshold": 75,
        "eero_id": 23,
        "band": "band_5GHz_full",
        "granularity": 60,
        "gap_data_placeholder": -1,
    },
    "get_network_scan": NETWORK,
    "get_updates": NETWORK,
    "get_support": NETWORK,
    "get_ac_compat": NETWORK,
    "get_ouicheck": {**NETWORK, "serial": "DEF456", "version": "7.3.1-2"},
    "get_data_usage": {**WINDOW, "timezone": "America/Toronto"},
    "get_data_usage_breakdown": {**WINDOW, "timezone": "America/Toronto"},
    "get_data_usage_report_settings": NETWORK,
    "get_device_data_usage": {
        **WINDOW,
        "device_mac": "00:00:5e:00:53:02",
        "timezone": "America/Toronto",
    },
    "get_devices_data_usage": {
        **WINDOW,
        "timezone": "America/Toronto",
        "profile_id": "profile-3",
    },
    "get_eero_data_usage": {
        **WINDOW,
        "eero_id": "node-2",
        "timezone": "America/Toronto",
    },
    "get_eeros_data_usage": {**WINDOW, "timezone": "America/Toronto"},
    "get_eeros_data_usage_summary": {**WINDOW, "timezone": "America/Toronto"},
    "get_profile_data_usage": {
        **WINDOW,
        "profile_id": "profile-3",
        "timezone": "America/Toronto",
    },
    "get_unprofiled_data_usage_summary": {**WINDOW, "timezone": "America/Toronto"},
    "get_unprofiled_devices_data_usage": {**WINDOW, "timezone": "America/Toronto"},
    "get_transfer_stats": {**NETWORK, "device_id": "00:00:5e:00:53:01"},
    "get_device_insights": {
        **WINDOW,
        "device_id": "00:00:5e:00:53:01",
        "insight_type": "blocked",
    },
    "get_devices_insights": {**WINDOW, "insight_type": "blocked"},
    "get_insights": {**WINDOW, "insight_type": "blocked"},
    "get_profile_devices_insights": {
        **WINDOW,
        "profile_id": "profile-3",
        "insight_type": "blocked",
    },
    "get_profile_insights": {
        **WINDOW,
        "profile_id": "profile-3",
        "insight_type": "blocked",
    },
    "get_profiles_insights": {**WINDOW, "insight_type": "blocked"},
    "get_notification_history": {**NETWORK, "timestamp": "2026-04-01T01:30:00Z"},
    "get_notification_settings": NETWORK,
    "has_unread_notifications": NETWORK,
    "get_profile": {**NETWORK, "profile_id": "profile-3"},
    "get_profile_devices": {**NETWORK, "profile_id": "profile-3"},
    "get_profiles": NETWORK,
    "get_schedules": {**NETWORK, "profile_id": "profile-3"},
    "get_blacklist": NETWORK,
    "get_advanced_content_filter": NETWORK,
    "get_dns_policy_applications": {**NETWORK, "profile_id": "profile-3"},
    "get_profile_dns_policies": {**NETWORK, "profile_id": "profile-3"},
    "get_power_saving_schedules": NETWORK,
    "get_account": {},
    "get_sms_countries": {},
    "get_invites": NETWORK,
    "get_members": NETWORK,
    "get_permissions": NETWORK,
    "get_entitlement_features": NETWORK,
    "get_model_capabilities": NETWORK,
    "get_premium_customer": {},
    "get_upsell_features": NETWORK,
    "get_backup_internet": NETWORK,
    "get_cellular_backup_events": NETWORK,
    "get_cellular_backup_usage": NETWORK,
    "discover_backup_ssids": NETWORK,
    "list_backup_access_points": NETWORK,
    "get_multistaticip": NETWORK,
    "get_routing": NETWORK,
    "get_reservations": NETWORK,
    "get_forwards": NETWORK,
    "get_subnet_content_filters": {**NETWORK, "subnet_id": "subnet-4"},
    "get_subnets_config": NETWORK,
    "get_dns_settings": NETWORK,
    "get_fast_transition": NETWORK,
    "get_security_settings": NETWORK,
    "get_sqm_settings": NETWORK,
    "get_thread": NETWORK,
    "get_wpa3_per_band": NETWORK,
}


@pytest.mark.parametrize("name,args", READS.items())
def test_reads(
    http: TestClient, eero: AsyncMock, name: str, args: dict[str, object]
) -> None:
    read = getattr(eero, name)
    for key in args:
        if not key.endswith(("_id", "serial", "_mac")):
            continue
        invalid = {**args, key: "/wrong/target"}
        assert rpc(http, "tools/call", name=name, arguments=invalid)["isError"]
    read.assert_not_awaited()
    read.return_value = {
        "meta": {"code": 200},
        "data": [
            {
                "enabled": False,
                "value": 0,
                "nested": {
                    "password": "hidden",
                    "dataset": "hidden",
                    "pskc": "hidden",
                    "qr_code": "hidden",
                },
            }
        ],
    }
    response = rpc(http, "tools/call", name=name, arguments=args)
    read.assert_awaited_once_with(**args)
    assert "hidden" not in str(response)
    record = response["structuredContent"]["data"][0]
    assert record["enabled"] is False and record["value"] == 0
    assert response["structuredContent"]["meta"] == {"code": 200}
    read.return_value = {"data": []}
    assert rpc(http, "tools/call", name=name, arguments=args)["structuredContent"] == {
        "data": []
    }
    read.side_effect = EeroNetworkException("private")
    error = rpc(http, "tools/call", name=name, arguments=args)
    assert error["isError"] and "private" not in str(error)


def test_transfer_totals_require_omitting_the_device(
    http: TestClient, eero: AsyncMock
) -> None:
    eero.get_transfer_stats.return_value = {"data": {"total": 25}}
    invalid = {**NETWORK, "device_id": ""}
    assert rpc(http, "tools/call", name="get_transfer_stats", arguments=invalid)[
        "isError"
    ]
    result = rpc(http, "tools/call", name="get_transfer_stats", arguments=NETWORK)
    assert result["structuredContent"] == {"data": {"total": 25}}
    eero.get_transfer_stats.assert_awaited_once_with(**NETWORK, device_id=None)


def test_wifi_bands(http: TestClient, eero: AsyncMock) -> None:
    modes = {"band_2_4GHz": "disabled", "band_5GHz_full": "transition"}
    eero.get_wpa3_per_band.return_value = {"data": modes}
    response = rpc(http, "tools/call", name="get_wpa3_per_band", arguments=NETWORK)
    assert response["structuredContent"]["data"] == modes
    invalid = {**READS["get_channel_utilization"], "band": "5GHz"}
    assert rpc(http, "tools/call", name="get_channel_utilization", arguments=invalid)[
        "isError"
    ]
    eero.get_channel_utilization.assert_not_awaited()


def test_thread_status_masks_commissioning_data(
    http: TestClient, eero: AsyncMock
) -> None:
    eero.get_thread.return_value = {
        "data": {
            "thread_enable": False,
            "networks": [
                {
                    "network_key": "hidden",
                    "active_operational_dataset": "hidden",
                    "tlvs": "hidden",
                    "pskc": "hidden",
                    "joiner_code": "hidden",
                }
            ],
        }
    }
    response = rpc(http, "tools/call", name="get_thread", arguments=NETWORK)
    assert response["structuredContent"]["data"]["thread_enable"] is False
    assert "hidden" not in str(response)
    eero.regenerate_thread_credentials.assert_not_awaited()


def test_backup_discovery_is_passive(http: TestClient, eero: AsyncMock) -> None:
    eero.discover_backup_ssids.return_value = {
        "data": {
            "state": "complete",
            "results": [{"ssid": "hidden", "password": "hidden"}],
        }
    }
    response = rpc(http, "tools/call", name="discover_backup_ssids", arguments=NETWORK)
    assert response["structuredContent"]["data"]["state"] == "complete"
    assert "hidden" not in str(response)
    eero.start_backup_ssid_discovery.assert_not_awaited()
    eero.backup_connectivity_check.assert_not_awaited()


def test_invitation_privacy(http: TestClient, eero: AsyncMock) -> None:
    eero.get_invites.return_value = {
        "data": [
            {
                "invite_role": "admin",
                "invite_url": "hidden",
                "invite_id": "hidden",
                "nested": {"code": "hidden", "href": "hidden"},
            }
        ]
    }
    response = rpc(http, "tools/call", name="get_invites", arguments=NETWORK)
    assert "hidden" not in str(response)
    assert response["structuredContent"]["data"][0]["invite_role"] == "admin"
    eero.query_invite.assert_not_awaited()


@pytest.mark.parametrize("name", ["get_account", "get_premium_customer"])
def test_account_privacy(http: TestClient, eero: AsyncMock, name: str) -> None:
    read = getattr(eero, name)
    read.return_value = {
        "data": {
            "networks": {"count": 2},
            "contact": {"value": "hidden"},
            "email": "hidden",
            "billing": {"address": "hidden"},
            "invoice_url": "hidden",
            "card": {"number": "hidden"},
            "mobile": "hidden",
            "user_token": "hidden",
        }
    }
    response = rpc(http, "tools/call", name=name)
    assert "hidden" not in str(response)
    assert response["structuredContent"]["data"]["networks"] == {"count": 2}
    read.assert_awaited_once_with()


def test_notification_privacy(http: TestClient, eero: AsyncMock) -> None:
    eero.get_notification_history.return_value = {
        "meta": {"code": 200},
        "data": [{"type": "offline", "message": "private", "link": "private"}],
    }
    response = rpc(
        http, "tools/call", name="get_notification_history", arguments=NETWORK
    )
    assert "private" not in str(response)
    assert response["structuredContent"]["data"][0]["type"] == "offline"
    eero.has_unread_notifications.return_value = {"data": {"has_unread": False}}
    response = rpc(
        http, "tools/call", name="has_unread_notifications", arguments=NETWORK
    )
    assert response["structuredContent"]["data"]["has_unread"] is False
    eero.mark_notifications_read.assert_not_awaited()


def test_usage_window(http: TestClient, eero: AsyncMock) -> None:
    for override in (
        {"start": "yesterday"},
        {"end": "2026-04-01T02:00:00+02:00"},
        {"cadence": "weekly"},
    ):
        assert rpc(
            http, "tools/call", name="get_data_usage", arguments={**WINDOW, **override}
        )["isError"]
    eero.get_data_usage.assert_not_awaited()


def test_discovery(http: TestClient, eero: AsyncMock) -> None:
    tools = {tool["name"]: tool for tool in rpc(http, "tools/list")["tools"]}
    assert set(tools) == {
        "get_networks",
        "get_eeros",
        "get_devices",
        *DEVICE_READS,
        *READS,
    }
    assert all(tool["annotations"]["readOnlyHint"] for tool in tools.values())
    assert not any(tool["annotations"]["destructiveHint"] for tool in tools.values())
    assert not tools["get_networks"]["inputSchema"]["properties"]
    for name in ("get_eeros", "get_devices"):
        assert tools[name]["inputSchema"]["required"] == ["network_id"]
    for name in DEVICE_READS:
        assert set(tools[name]["inputSchema"]["required"]) == {
            "network_id",
            "device_id",
        }


def test_networks(http: TestClient, eero: AsyncMock) -> None:
    eero.get_networks.return_value = {
        "meta": {"code": 200},
        "data": {
            "networks": {
                "count": 3,
                "data": [
                    {"name": "Home", "status": "error", "url": "/2.2/networks/72"},
                    {"name": "Home", "status": "offline"},
                    {"id": 3},
                ],
            }
        },
    }
    result = rpc(http, "tools/call", name="get_networks")
    assert result["structuredContent"] == eero.get_networks.return_value
    eero.get_networks.return_value = {"data": []}
    assert (
        rpc(http, "tools/call", name="get_networks")["structuredContent"]["data"] == []
    )


def test_eeros(http: TestClient, eero: AsyncMock) -> None:
    eero.get_eeros.return_value = {
        "data": [
            {
                "location": "Hall",
                "status": "online",
                "gateway": True,
                "extra": {"password": "hidden-value", "otp": "hidden-code"},
            },
            {"location": "Office", "status": "offline"},
            {"location": None, "status": " "},
        ]
    }
    result = rpc(http, "tools/call", name="get_eeros", arguments={"network_id": "72"})
    eero.get_eeros.assert_awaited_once_with(network_id="72")
    eero.get_networks.assert_not_awaited()
    assert "hidden" not in str(result)
    nodes = result["structuredContent"]["data"]
    assert nodes[0]["gateway"] is True
    assert nodes[1:] == eero.get_eeros.return_value["data"][1:]


@pytest.mark.parametrize("name", ["get_eeros", "get_devices"])
def test_requires_bare_network_id(http: TestClient, eero: AsyncMock, name: str) -> None:
    for identifier in ("", "/networks/72"):
        result = rpc(
            http, "tools/call", name=name, arguments={"network_id": identifier}
        )
        assert result["isError"]
    getattr(eero, name).assert_not_awaited()


def test_devices(http: TestClient, eero: AsyncMock) -> None:
    args = {"network_id": "home-42"}
    device = {"hostname": "laptop", "connection": {"wired": False}}
    eero.get_devices.return_value = {
        "meta": {"code": 200},
        "data": [device, {"extra": {"passcode": "hidden-code"}}],
    }
    result = rpc(http, "tools/call", name="get_devices", arguments=args)
    eero.get_devices.assert_awaited_once_with(network_id="home-42")
    assert "hidden-code" not in str(result)
    response = result["structuredContent"]
    assert response["meta"] == {"code": 200}
    assert response["data"][0] == device
    assert "passcode" in response["data"][1]["extra"]

    eero.get_devices.return_value = {"data": []}
    result = rpc(http, "tools/call", name="get_devices", arguments=args)
    assert result["structuredContent"] == {"data": []}


@pytest.mark.parametrize("name", DEVICE_READS)
def test_device_reads(http: TestClient, eero: AsyncMock, name: str) -> None:
    read = getattr(eero, name)
    for network, device in [
        ("/networks/72", "00:00:5e:00:53:01"),
        ("72", "/devices/1"),
        ("72", "00:00:5e:00:53"),
    ]:
        args = {"network_id": network, "device_id": device}
        assert rpc(http, "tools/call", name=name, arguments=args)["isError"]
    read.assert_not_awaited()

    read.return_value = {
        "meta": {"code": 200},
        "data": {"model": "Laptop", "extra": {"password": "hidden-value"}},
    }
    for mac in ("00:00:5e:00:53:01", "00-00-5E-00-53-01", "00005e005301"):
        args = {"network_id": "72", "device_id": mac}
        result = rpc(http, "tools/call", name=name, arguments=args)
        read.assert_awaited_with(**args)
        assert "hidden-value" not in str(result)
        response = result["structuredContent"]
        assert response["meta"] == {"code": 200}
        assert response["data"]["model"] == "Laptop"
        assert "password" in response["data"]["extra"]


def test_failures_are_not_empty_results(http: TestClient, eero: AsyncMock) -> None:
    eero.get_networks.side_effect = [
        EeroAuthenticationException("private"),
        EeroNetworkException("private"),
        {"data": {}},
    ]
    for message in ("/auth", "unavailable", "unavailable"):
        result = rpc(http, "tools/call", name="get_networks")
        assert result["isError"] and message in result["content"][0]["text"]
        assert "private" not in str(result)


def test_access_logs(
    http: TestClient, eero: AsyncMock, capsys: pytest.CaptureFixture[str]
) -> None:
    eero.get_speed_tests.return_value = {"data": ["private-result"]}
    eero.get_data_usage.side_effect = EeroNetworkException("private-upstream")
    rpc(http, "tools/list")
    with ThreadPoolExecutor(max_workers=2) as pool:
        success = pool.submit(
            rpc,
            http,
            "tools/call",
            name="get_speed_tests",
            arguments={
                "network_id": "private-home",
                "limit": 3,
                "start_time": "private-time",
                "cadence": "daily",
                "unknown": "private-value",
            },
        )
        failure = pool.submit(
            rpc, http, "tools/call", name="get_data_usage", arguments=WINDOW
        )
        assert success.result()["structuredContent"] == {"data": ["private-result"]}
        assert failure.result()["isError"]

    logs = capsys.readouterr()
    assert "private" not in logs.out + logs.err and "home-42" not in logs.out
    records = [json.loads(line) for line in logs.out.splitlines()]
    assert len(records) == len({r["request_id"] for r in records}) == 3
    assert records[0]["mcp_method"] == "tools/list" and "tool" not in records[0]
    for record in records:
        assert record["status"] == 200 and record["path"] == "/mcp"
        assert record["method"] == "POST" and record["duration_ms"] >= 0
        assert datetime.fromisoformat(record["timestamp"]).utcoffset() == timedelta(0)
    calls = {r["tool"]: r for r in records[1:]}
    speed, usage = calls["get_speed_tests"], calls["get_data_usage"]
    assert speed["mcp_method"] == usage["mcp_method"] == "tools/call"
    assert speed["outcome"] == "success"
    assert speed["arguments"] == {"network_id": "[masked]", "limit": 3}
    assert usage["outcome"] == "error"
    assert usage["arguments"] == {**WINDOW, "network_id": "[masked]"}


def test_undispatched_access_logs(
    http: TestClient, eero: AsyncMock, capsys: pytest.CaptureFixture[str]
) -> None:
    http.get(
        "/private-path?private-query", headers={"Authorization": "Bearer private-token"}
    )
    http.post(
        "/mcp",
        headers={
            "Authorization": "Bearer test",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
        content="private-body",
    )
    rpc(http, "tools/call", name="private-name")
    logs = capsys.readouterr()
    assert "private" not in logs.out + logs.err
    records = [json.loads(line) for line in logs.out.splitlines()]
    assert [r["status"] for r in records] == [401, 400, 200]
    assert records[0]["path"] == "unmatched"
    assert all(
        set(r) == {"timestamp", "request_id", "method", "path", "status", "duration_ms"}
        for r in records
    )
