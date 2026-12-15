# Publish Eero MCP with Cloudflare Tunnel

Use a dedicated hostname such as `mesh.example.org` on a domain you manage in Cloudflare. The connector makes outbound connections. Keep Docker bound to `127.0.0.1` and complete [local Eero sign-in](../README.md#run-with-docker-compose) first. You can still use plain `docker compose up -d` without a tunnel.

## Choose how clients authenticate

Keep your existing [MCP authentication](../README.md#connect-an-agent). The tunnel token only connects `cloudflared` to Cloudflare. It does not authorize tool calls.

- **Bearer:** Keep a strong `MCP_TOKEN` and configure your agent to send it on each request. For **v0.2.0** (including `:latest` while it points to that release), set the route's **HTTP Host Header** to `127.0.0.1:8080`. That version accepts only loopback hosts in bearer mode. Current source builds accept the public hostname without an override.
- **OAuth:** Set `MCP_OAUTH_RESOURCE=https://mesh.example.org/mcp` and register that exact resource and the `eero:read` grant in Pocket ID. Preserve the public Host on both paths. Do not use the bearer override. Existing clients must use the new resource URL and sign in again.

## Create a tunnel and restrict its routes

1. In the [Cloudflare dashboard](https://dash.cloudflare.com/), open **Networking → Tunnels → Create Tunnel**. Create a dedicated remotely managed tunnel named `eero-mcp`. Select **Docker** and copy only the value after `--token`. Compose runs the connector for you.
2. Under **Routes → Add route → Published application**, select your hostname and enter the **Path** expression below for your mode. Choose **HTTP** and enter `eero-mcp:8080` as the service. Apply the Host setting above and save. The service uses Docker DNS and the container port even if you changed `MCP_PORT` on the host.

   - Bearer: `^/mcp$`
   - OAuth: `^/(mcp|[.]well-known/oauth-protected-resource/mcp)$`

3. Check that unmatched paths return **404**. Do not leave the path blank or add a wildcard or fallback route to Eero MCP. **Cloudflare enforces this boundary.** A hostname-wide route would also expose `/auth`, which has no MCP authentication, even during account recovery.
4. Add the following line to the existing private `.env` beside `compose.yaml`, replacing the placeholder. Keep the file owner-only. Do not share rendered Compose output because it contains credentials.

   ```dotenv
   CLOUDFLARE_TUNNEL_TOKEN=<connector token>
   ```

## Start and verify

Run from the repository root. For local builds replace `compose.yaml` with `compose.local.yaml` in every command.

```sh
docker compose -f compose.yaml -f compose.cloudflare.yaml up -d
docker compose -f compose.yaml -f compose.cloudflare.yaml ps
```

Wait for a healthy connector in Cloudflare. Substitute your hostname and check the status codes without sending credentials:

```sh
curl -sS -o /dev/null -w '%{http_code}\n' https://mesh.example.org/auth
curl -sS -o /dev/null -w '%{http_code}\n' https://mesh.example.org/mcp
```

Expect **404** for `/auth` and **401** for `/mcp`. If setup is reachable, stop the connector immediately and correct the route. In OAuth mode also check `https://mesh.example.org/.well-known/oauth-protected-resource/mcp` returns JSON with the exact public resource and issuer. Connect the authenticated agent to `https://mesh.example.org/mcp` and confirm tool discovery lists `get_networks`.

For **400 Invalid host header**, check the image version and Host setting. For **502**, check the service address: `localhost` inside the connector refers to the connector itself. If the connector is offline, check the token and [outbound network requirements](https://developers.cloudflare.com/tunnel/get-started/).

## Stop public access

Remove just the connector before deleting its token from `.env`. Starting ordinary Compose alone does not stop an existing connector.

```sh
docker compose -f compose.yaml -f compose.cloudflare.yaml rm -sf cloudflared
```

This leaves the local service and saved Eero credentials intact. If retiring the tunnel, remove the published route, any remaining DNS record and the tunnel in Cloudflare. Restore any previous OAuth resource and client configuration if switching back to a private hostname.
