import json
import re
from unittest.mock import AsyncMock, patch

import pytest
from starlette.testclient import TestClient

from server import app


@pytest.mark.parametrize("restored", [False, True])
def test_connected_setup_is_read_only(
    restored: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    origin = "https://setup.example.org:8443"
    headers = {"Origin": origin}
    email = {"email": "owner@example.com"}
    code = {"code": "private-code", "attempt": "stale"}
    login = AsyncMock(is_authenticated=restored, credentials_persisted=True)
    with patch("server.mcp"), patch("server.client") as client:
        client.return_value.__aenter__.return_value = login
        with TestClient(app, base_url=origin, headers=headers) as http:
            if not restored:
                assert 'name="email"' in http.get("/auth").text
                wrong_origin = {"Origin": "https://setup.example.org"}
                assert (
                    http.post("/auth", headers=wrong_origin, data=email).status_code
                    == 403
                )
                login.login.assert_not_awaited()
                login.login.return_value = True
                form = http.post("/auth", data=email)
                attempt = re.search(r'name="attempt" value="([^"]+)"', form.text)
                assert attempt
                code["attempt"] = attempt[1]
                assert (
                    http.post("/auth", headers=wrong_origin, data=code).status_code
                    == 403
                )
                login.verify.assert_not_awaited()
                # A pending OTP already gives the SDK an in-memory token.
                login.is_authenticated = True
                login.verify.side_effect = [False, True]
                assert 'name="code"' in http.post("/auth", data=code).text
                assert "Eero MCP is connected." in http.post("/auth", data=code).text
                login.reset_mock()

            page = http.get("/auth")
            assert page.status_code == 200 and "Eero MCP is connected." in page.text
            assert "<form" not in page.text and "<input" not in page.text
            assert "owner@example.com" not in page.text
            assert http.head("/auth").content == b""
            for submission in (email, code):
                assert http.post("/auth", data=submission).status_code == 403
            login.login.assert_not_awaited()
            login.verify.assert_not_awaited()
            logs = capsys.readouterr()
            assert email["email"] not in logs.out + logs.err
            assert code["code"] not in logs.out + logs.err
            assert code["attempt"] not in logs.out + logs.err
            records = [json.loads(line) for line in logs.out.splitlines()]
            assert len(records) == (4 if restored else 10)
            assert all(r["path"] == "/auth" and "arguments" not in r for r in records)
            assert [r["status"] for r in records[-2:]] == [403, 403]
            assert http.get("/mcp").status_code == 401


def test_setup_error_log(capsys: pytest.CaptureFixture[str]) -> None:
    origin = "http://localhost:8000"
    with patch("server.mcp"), patch("server.client") as client:
        login = AsyncMock(is_authenticated=False)
        login.login.side_effect = RuntimeError("private-exception")
        client.return_value.__aenter__.return_value = login
        with TestClient(app, base_url=origin, raise_server_exceptions=False) as http:
            response = http.post(
                "/auth",
                headers={"Origin": origin},
                data={"email": "private@example.com"},
            )
            assert response.status_code == 500
    logs = capsys.readouterr()
    assert "private" not in logs.out + logs.err
    assert json.loads(logs.out)["status"] == 500


def test_failed_save_keeps_setup_available() -> None:
    origin = "http://localhost:8000"
    login = AsyncMock(is_authenticated=False, credentials_persisted=False)
    with patch("server.mcp"), patch("server.client") as client:
        client.return_value.__aenter__.return_value = login
        with TestClient(app, base_url=origin, headers={"Origin": origin}) as http:
            http.post("/auth", data={"email": "owner@example.com"})
            login.is_authenticated = True
            response = http.post(
                "/auth", data={"code": "123456", "attempt": app.state.pending}
            )
            assert "Could not save" in response.text
            assert 'name="email"' in http.get("/auth").text
