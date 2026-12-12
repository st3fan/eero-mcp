import asyncio
import os
from urllib.parse import urlsplit

import jwt
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import AnyHttpUrl, UrlConstraints


class HTTPSUrl(AnyHttpUrl):
    # Adding a trailing slash changes the issuer identifier.
    _constraints = UrlConstraints(allowed_schemes=["https"], preserve_empty_path=True)


def configured_url(name: str) -> HTTPSUrl:
    value = os.getenv(name, "")
    try:
        url = HTTPSUrl(value)
        if (
            str(url) == value
            and url.username is None
            and url.password is None
            and url.query is None
            and url.fragment is None
            and "*" not in value
        ):
            return url
    except ValueError:
        pass
    raise ValueError(
        f"Set {name} to a canonical HTTPS URL without credentials, query or fragment"
    )


class PocketID:
    def __init__(self) -> None:
        issuer = configured_url("MCP_OAUTH_ISSUER")
        resource = configured_url("MCP_OAUTH_RESOURCE")
        if (
            resource.path != "/mcp"
            or not resource.host
            or resource.host in {"localhost", "127.0.0.1"}
        ):
            raise ValueError(
                "MCP_OAUTH_RESOURCE must use a dedicated HTTPS host and /mcp"
            )
        self.host = resource.host
        self.settings = AuthSettings(
            issuer_url=issuer,
            resource_server_url=resource,
            required_scopes=["eero:read"],
            validate_token_resource=True,
        )
        self.resource = str(resource)
        self.transport = TransportSecuritySettings(
            allowed_hosts=[urlsplit(self.resource).netloc],
            allowed_origins=[self.resource.removesuffix("/mcp")],
        )
        self.keys = jwt.PyJWKClient(
            str(configured_url("MCP_OAUTH_JWKS_URL")), timeout=5
        )

    async def verify_token(self, token: str) -> AccessToken | None:
        algorithms = ["RS256", "ES256", "EdDSA"]
        try:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if (
                header.get("typ") != "at+jwt"
                or header.get("alg") not in algorithms
                or not isinstance(kid, str)
                or not kid
            ):
                return None
            key = await asyncio.to_thread(self.keys.get_signing_key, kid)
            if key.algorithm_name != header["alg"]:
                return None
            claims = jwt.decode(
                token,
                key,
                algorithms=algorithms,
                issuer=str(self.settings.issuer_url),
                audience=self.resource,
                options={
                    "require": ["iss", "aud", "sub", "exp", "iat", "client_id", "jti"]
                },
            )
        except (jwt.PyJWTError, ValueError, TypeError, OverflowError):
            return None

        scopes = claims.get("scope", "")
        if (
            not isinstance(scopes, str)
            or any(
                not isinstance(claims[k], str) or not claims[k].strip()
                for k in ("sub", "client_id", "jti")
            )
            or any(
                type(claims[k]) is not int for k in ("exp", "iat", "nbf") if k in claims
            )
            or claims["sub"].startswith("client-")
            or claims.get("gty") == "client_credentials"
            or claims.get("grant_type") == "client_credentials"
        ):
            return None
        return AccessToken(
            token=token,
            client_id=claims["client_id"],
            subject=claims["sub"],
            scopes=scopes.split(),
            expires_at=claims["exp"],
            resource=self.resource,
        )


def configured_oauth() -> PocketID | None:
    match os.getenv("MCP_AUTH_MODE", "bearer"):
        case "bearer":
            return None
        case "oauth":
            return PocketID()
        case _:
            raise ValueError("MCP_AUTH_MODE must be bearer or oauth")
