import io
import json
import runpy
import time
from unittest.mock import AsyncMock, patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from jwt.algorithms import ECAlgorithm
from starlette.testclient import TestClient

from oauth import configured_oauth

ORIGIN = "https://mesh.example.org"
ISSUER = "https://id.example.org"
METADATA = "/.well-known/oauth-protected-resource/mcp"


@pytest.fixture(autouse=True)
def configure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MCP_TOKEN", raising=False)
    monkeypatch.setenv("MCP_AUTH_MODE", "oauth")
    monkeypatch.setenv("MCP_OAUTH_ISSUER", ISSUER)
    monkeypatch.setenv("MCP_OAUTH_RESOURCE", ORIGIN + "/mcp")
    monkeypatch.setenv("MCP_OAUTH_JWKS_URL", ISSUER + "/keys")


@pytest.mark.parametrize(
    "name,value",
    [
        ("MCP_AUTH_MODE", "other"),
        ("MCP_OAUTH_ISSUER", ""),
        ("MCP_OAUTH_JWKS_URL", "http://id.example.org/keys"),
        ("MCP_OAUTH_RESOURCE", ORIGIN + "/mcp/"),
        ("MCP_OAUTH_RESOURCE", ORIGIN + "/mcp?query"),
    ],
)
def test_invalid_configuration(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=name):
        configured_oauth()


def test_pocket_id(monkeypatch: pytest.MonkeyPatch) -> None:
    now = int(time.time())
    key = ec.generate_private_key(ec.SECP256R1())
    rotated = ec.generate_private_key(ec.SECP256R1())

    def jwks(signing_key: ec.EllipticCurvePrivateKey, kid: str) -> io.BytesIO:
        public = json.loads(ECAlgorithm.to_jwk(signing_key.public_key()))
        return io.BytesIO(json.dumps({"keys": [{**public, "kid": kid}]}).encode())

    def sign(
        signing_key: ec.EllipticCurvePrivateKey = key,
        kid: str = "one",
        typ: str = "at+jwt",
        **changes: object,
    ) -> str:
        return jwt.encode(
            {
                "iss": ISSUER,
                "sub": "owner",
                "aud": ORIGIN + "/mcp",
                "iat": now,
                "exp": now + 300,
                "client_id": "agent",
                "jti": "id",
                "scope": "openid eero:read",
                **changes,
            },
            signing_key,
            algorithm="ES256",
            headers={"typ": typ, "kid": kid},
        )

    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    with (
        patch("eero.EeroClient") as client,
        patch("urllib.request.build_opener") as opener,
        patch("jwt.jwks_client.time") as clock,
    ):
        clock.monotonic.return_value = 100
        fetch = opener.return_value.open
        fetch.side_effect = [jwks(key, "one"), jwks(rotated, "two")]
        eero = AsyncMock(is_authenticated=True)
        eero.get_networks.return_value = {"data": []}
        client.return_value.__aenter__.return_value = eero
        app = runpy.run_path("server.py")["app"]
        with TestClient(
            app,
            base_url=ORIGIN,
            headers={"Accept": "application/json, text/event-stream"},
        ) as http:
            metadata = http.get(METADATA).json()
            assert metadata["resource"] == ORIGIN + "/mcp"
            assert metadata["authorization_servers"] == [ISSUER]
            assert metadata["scopes_supported"] == ["eero:read"]
            assert http.get("/auth").status_code == 200
            assert http.get("https://setup.example.org:8443/auth").status_code == 200
            assert http.get("http://localhost:8000/auth").status_code == 200
            assert (
                http.get(METADATA, headers={"Host": "other.example.org"}).status_code
                == 400
            )
            for method in ("POST", "GET", "DELETE"):
                response = http.request(method, "/mcp")
                assert response.status_code == 401
                assert (
                    f'resource_metadata="{ORIGIN}{METADATA}"'
                    in response.headers["www-authenticate"]
                )

            def call(token: str) -> int:
                return http.post(
                    "/mcp", json=request, headers={"Authorization": "Bearer " + token}
                ).status_code

            assert call(sign()) == 200
            monkeypatch.setenv("MCP_TOKEN", "old-token")
            assert call("old-token") == 401
            assert call(sign(scope="preview:operate")) == 403
            for invalid in [
                sign(typ="JWT"),
                sign(rotated),
                sign(iss=ISSUER + "/"),
                sign(aud=ORIGIN),
                sign(sub="client-123"),
                sign(sub=""),
                sign(client_id=""),
                sign(jti=None),
                sign(iat=now + 100),
                sign(exp=now - 1),
                sign(nbf=now + 100),
                sign(grant_type="client_credentials"),
            ]:
                assert call(invalid) == 401
            assert fetch.call_count == 1
            clock.monotonic.return_value += 31
            http.headers["Authorization"] = "Bearer " + sign(rotated, kid="two")
            assert (
                http.post(
                    "/mcp",
                    json=request,
                    headers={"Origin": "https://other.example.org"},
                ).status_code
                == 403
            )
            response = http.post(
                "/mcp",
                json={
                    **request,
                    "method": "tools/call",
                    "params": {"name": "get_networks"},
                },
            )
            assert response.json()["result"]["structuredContent"] == {"data": []}
            assert fetch.call_count == 2
