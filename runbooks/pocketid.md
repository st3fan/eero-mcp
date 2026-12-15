# Connect an agent through Pocket ID v3

Use Pocket ID to decide which people and agents can read your Eero account. Complete [Eero sign-in](../README.md#run-with-docker-compose) privately first. OAuth protects `/mcp` only. Keep `/auth` owner-only even after setup, since it reopens during account recovery.

Replace `id.example.org` with your Pocket ID host and `mesh.example.org` with your Eero MCP host. Use **`https://mesh.example.org/mcp`** consistently in Pocket ID, Compose and the agent. The `/mcp` suffix matters. The Docker service address and the Pocket ID sign-in URL are different from this resource.

## 1. Create the API and its read permission

1. In Pocket ID, open **Administration → Configuration → Features**. Enable **APIs** and, for automatic client registration, **Client ID metadata documents**.
2. Under **Administration → APIs**, add an API named `Eero MCP`. Set its resource URI to `https://mesh.example.org/mcp` and save. If the existing API points to a previous hostname, create one for the new resource.
3. Open **Permissions** on that API. Add the key `eero:read` with the name `Read Eero network information` and save. Eero MCP requires this exact API permission for every tool. Creating a custom identity claim won't grant it.
4. Leave **Allow all metadata document clients** off. Create or choose a group containing only the owner. Every authorized person sees the same saved Eero account.

## 2. Configure the server and HTTPS route

Read Pocket ID's public discovery document. Copy `issuer` and `jwks_uri` exactly, including any trailing slash on the issuer. The server uses the public keys at `jwks_uri` to verify access tokens.

```sh
curl -fsS https://id.example.org/.well-known/openid-configuration | jq '{issuer, jwks_uri, client_id_metadata_document_supported}'
```

Edit the existing private `.env` next to `compose.yaml`. Substitute the discovered values in this example. OAuth mode ignores `MCP_TOKEN`, so existing fixed-token clients must sign in again. No OAuth client secret goes on Eero MCP.

```dotenv
MCP_AUTH_MODE=oauth
MCP_OAUTH_ISSUER=https://id.example.org
MCP_OAUTH_JWKS_URL=https://id.example.org/.well-known/jwks.json
MCP_OAUTH_RESOURCE=https://mesh.example.org/mcp
```

Forward only `/mcp` and `/.well-known/oauth-protected-resource/mcp` to the service. Preserve the external `Host` header on both paths. ChatGPT needs to reach these endpoints and Pocket ID from outside your LAN. If using [Cloudflare Tunnel](cloudflare.md), use its OAuth path rule and remove any bearer Host override.

Recreate the service with `docker compose up -d`. With Cloudflare, use `docker compose -f compose.yaml -f compose.cloudflare.yaml up -d` instead. For a source build, use `-f compose.local.yaml` in place of `-f compose.yaml`.

Check discovery before configuring the agent:

```sh
curl -sS -D - -o /dev/null https://mesh.example.org/mcp
curl -fsS https://mesh.example.org/.well-known/oauth-protected-resource/mcp | jq '{resource, authorization_servers, scopes_supported}'
```

The first request should return **401** with `WWW-Authenticate: Bearer` and a `resource_metadata` URL. The second should return **200** with the exact `/mcp` resource, your Pocket ID issuer and `eero:read`.

## 3. Register the agent

With Client ID Metadata Documents (CIMD), the agent identifies itself with an HTTPS URL. In **Administration → Configuration → OIDC → Allowed metadata document URLs**, add only the exact URL for the agent you trust and save. If discovery does not advertise CIMD, use manual registration below.

### OpenCode v2

Allow `https://opencode.ai/oauth/opencode/client.json`. Replace the `eero` entry in the active `opencode.json`, removing `oauth: false` and any fixed `Authorization` header. A project entry with the same name overrides the global one.

```json
{
  "mcp": {
    "servers": {
      "eero": {
        "type": "remote",
        "url": "https://mesh.example.org/mcp",
        "oauth": { "scope": "eero:read" }
      }
    }
  }
}
```

Restart OpenCode, run `opencode mcp list`, then `opencode mcp auth eero` to start registration. For manual registration, create a **Public** client with PKCE in Pocket ID. Register the exact loopback callback you configured in [OpenCode](https://github.com/anomalyco/opencode/blob/dev/services/site/src/docs/content/mcp-servers.mdx#oauth). Add the issued `client_id` and matching `redirect_uri` to the `oauth` object alongside `scope`.

### ChatGPT

Add a custom MCP server with the URL `https://mesh.example.org/mcp`, select **OAuth**, then **CIMD**. Allow the exact client metadata URL displayed by ChatGPT, such as `https://chatgpt.com/oauth/client.json`. Some connections use a callback-specific URL. Start sign-in once.

If Pocket ID can't register that document, create a **Confidential** client under **Administration → Clients**. Enable PKCE and copy the exact [redirect URI shown by ChatGPT](https://developers.openai.com/plugins/build/auth#redirect-url) into **Callback URLs**. Choose the manual credentials option in ChatGPT and enter the generated client ID and secret there. Keep the interactive authorization-code flow. Eero MCP rejects machine-to-machine tokens.

## 4. Grant access and test the connection

Allowing a metadata URL lets Pocket ID register the client. **It does not grant access to Eero.** The first sign-in may fail before you save this grant.

1. In **Administration → Clients**, select the agent and open **Access**. Under **Who can sign in**, allow only the owner group.
2. Under **API access**, add `Eero MCP`. Select **On behalf of people** (user-delegated access), check `eero:read` and save. Repeat for each trusted agent.
3. Retry sign-in, authenticate with your passkey and approve the permission. Confirm the agent lists `get_networks`. Ask it to list your networks and compare the result with the Eero app.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| OpenCode says the server is not OAuth-capable | Check the active `mcp.servers.eero` entry, including project overrides. Remove the old bearer settings and restart OpenCode. |
| Pocket ID says the client does not exist | Compare the requested `client_id` with the allowed metadata URL or manually registered client ID. Check that Pocket ID can fetch the document. Use manual registration if needed. |
| Invalid `resource` or `scope` | Compare the requested URL with the API resource, including `/mcp`. Verify the permission key and the saved grant on this client for this API. |
| 401 after sign-in | Confirm the agent uses an access token for this resource. Check issuer and key discovery, remove any fixed header and sign in again. |
| 403 after sign-in | Check the delegated permission and sign in again for a fresh token. If the client sends `Origin`, it must match the external HTTPS origin. Check proxy access rules too. |

To revoke access, remove the client's grant and revoke its refresh tokens in Pocket ID. Issued access tokens can remain valid until expiry. For immediate cutoff, block access at the proxy.
