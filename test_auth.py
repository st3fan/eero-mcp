import re
from unittest.mock import AsyncMock, patch

import pytest
from starlette.testclient import TestClient

from server import app


@pytest.mark.parametrize("restored", [False, True])
def test_connected_setup_is_read_only(restored: bool) -> None:
    origin = "http://localhost:8000"
    headers = {"Origin": origin}
    email = {"email": "owner@example.com"}
    code = {"code": "123456", "attempt": "stale"}
    login = AsyncMock(is_authenticated=restored, credentials_persisted=True)
    with patch("server.mcp"), patch("server.client") as client:
        client.return_value.__aenter__.return_value = login
        with TestClient(app, base_url=origin, headers=headers) as http:
            if not restored:
                assert 'name="email"' in http.get("/auth").text
                login.login.return_value = True
                form = http.post("/auth", data=email)
                attempt = re.search(r'name="attempt" value="([^"]+)"', form.text)
                assert attempt
                code["attempt"] = attempt[1]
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
