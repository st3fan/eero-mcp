# eero-mcp

![Pixel art of two mesh routers linked to a chat assistant on a vintage computer at sunset.](assets/pixel-mesh.webp)

Ask an MCP agent about your Eero networks, mesh nodes and client devices. These read-only tools report what Eero sees:

- `get_networks()` lists the account's networks. A network reporting `error` may still have working nodes.
- `get_eeros(network_id)` lists mesh nodes for one network. Pass the ID as a string, for example `"72"` for `/2.2/networks/72` in the network's `url`.
- `get_devices(network_id)` lists client devices for one network using the same bare ID.

For one client, pass the same network ID and supply its MAC address separately as `device_id`, for example `"00:00:5e:00:53:01"`. The SDK masks `mac` in `get_devices`. Use the address shown in the device's settings for that network. Names, masked values and URLs are not valid device IDs.

- `get_device(network_id, device_id)` reads the client’s details.
- `get_device_labels(network_id, device_id)` reads hardware and manufacturer labels.
- `get_device_priority(network_id, device_id)` reads the device record for priority information. If priority is missing, its state is unknown.

All tools return the `eero-api` response directly in MCP `structuredContent`, preserving `meta`, `data` and nested fields. The SDK masks sensitive fields by key name. Missing statuses stay missing and do not imply an outage. A failed check returns a tool error.

## More read-only tools

Use the bare `network_id` from `get_networks` for network reads. Tool discovery lists required arguments and optional filters. Availability depends on your account, subscription and hardware.

| Ask your agent | Tools and inputs |
| --- | --- |
| What does my network report, and how fast was the last test? | `get_network`, `get_guest_network`, `get_premium_status`, `get_speed_tests` (optional `limit`, `start_time`, `end_time`). No test is started. |
| Which clients are attached to a particular node and what does the node report? | `get_connections`, `get_eero`, `get_eero_support`, `get_led_status`, `get_nightlight`. Supply `eero_id` for a node, or the owner’s `eero_serial` alone for support. |
| What did the most recent diagnostic check report? | `get_diagnostics`. |
| What happened around the time Wi-Fi slowed down? | `get_app_events`, `get_channel_utilization`, `get_network_scan`. Use `start` and `end` for utilization, `timestamp` and `page_size` for event pagination. |
| Does Eero report an available or scheduled firmware update? | `get_updates`. |
| Which support contacts does Eero list for this network? | `get_support`. |
| What AC compatibility information does Eero report for my network? | `get_ac_compat`. |
| What does Eero’s OUI check report for this hardware and version? | `get_ouicheck`. Supply `serial` and `version` from your hardware. |
| How much data did the network, a node, a profile or a client use in a given period? | `get_data_usage`, `get_data_usage_breakdown`, `get_data_usage_report_settings`, `get_device_data_usage`, `get_devices_data_usage`, `get_eero_data_usage`, `get_eeros_data_usage`, `get_eeros_data_usage_summary`, `get_profile_data_usage`, `get_unprofiled_data_usage_summary`, `get_unprofiled_devices_data_usage`. For series use ISO 8601 `start` and `end`, hourly or daily `cadence` and optional `timezone`. Target a bare `eero_id`, `profile_id` or owner-supplied `device_mac` where applicable. |
| What transfer statistics are available for this network or one client? | `get_transfer_stats`. Omit `device_id` for totals or supply a MAC for one client. |
| How did the reported counts of blocked or inspected activity change over time? | `get_device_insights`, `get_devices_insights`, `get_insights`, `get_profile_devices_insights`, `get_profile_insights`, `get_profiles_insights`. Supply ISO 8601 `start` and `end`, daily or hourly `cadence`, and `insight_type` such as `blocked`. Individual reads need `profile_id` or an owner-supplied MAC as `device_id`. |
| What alerts did Eero send, which are enabled and are any unread? | `get_notification_history`, `get_notification_settings`, `has_unread_notifications`. History accepts a `timestamp` cursor. Free-form messages and links are masked. Reading alerts leaves them unread. |
| Which devices belong to a household profile? | `get_profile`, `get_profile_devices`, `get_profiles`. Use a bare `profile_id` for one profile. |
| Is there a scheduled pause that might explain a device losing access? | `get_schedules`. Supply `profile_id`. |
| Which clients does Eero report as blocked? | `get_blacklist`. |
| What filtering or application rules apply to a profile? | `get_advanced_content_filter`, `get_dns_policy_applications`, `get_profile_dns_policies`. Profile reads need `profile_id`. |
| When is the network scheduled to use power saving? | `get_power_saving_schedules`. |
| Which account information and supported SMS regions does Eero report? | `get_account`, `get_sms_countries`. No network ID required. |
| Who has access to the selected network and which invitations remain pending? | `get_invites`, `get_members`. Invites may be unavailable. Redemption fields are masked. |
| What access does my account have on this particular network? | `get_permissions`. |
| Which features are available to this network and supported by its hardware? | `get_entitlement_features`, `get_model_capabilities`, `get_premium_customer`, `get_upsell_features`. `get_premium_customer` takes no network ID. |
| Has the network used cellular backup and how much data did it consume? | `get_backup_internet`, `get_cellular_backup_events`, `get_cellular_backup_usage`. |
| Which fallback access points are configured and what did the last discovery report? | `discover_backup_ssids`, `list_backup_access_points`. |
| Does this network have a multi-static-IP configuration? | `get_multistaticip`. |
| What routing information does Eero report for the selected network? | `get_routing`. |
| Which IP addresses has the owner reserved for clients? | `get_reservations`. |
| Which port-forwarding rules are configured on my network? | `get_forwards`. |
| What subnets are configured and which content filters apply to a selected subnet? | `get_subnet_content_filters`, `get_subnets_config`. Filters require `subnet_id`. |
| Which DNS settings are active for IPv4 and IPv6? | `get_dns_settings`. Returns the full network record. |
| Which network security features and roaming settings does Eero report? | `get_fast_transition`, `get_security_settings`. Security settings return the full network record. |
| Is Smart Queue Management configured for this network? | `get_sqm_settings`. Returns the full network record. |
| What does Eero report about Thread on this network? | `get_thread`. |
| Which WPA3 mode is reported for each band? | `get_wpa3_per_band`. |

## Run with Docker Compose

Use a private, single-owner machine with Docker and Compose. From a fresh checkout, create a random MCP token once and start the latest stable image from GitHub Container Registry:

```sh
umask 077
printf 'MCP_TOKEN=%s\n' "$(openssl rand -hex 32)" > .env
docker compose up -d
```

Open http://127.0.0.1:8080/auth in your browser. Enter your Eero email address and then the one-time code Eero sends you. Once the verified session is saved in `/app/data/session.json` on the `credentials` volume, `/auth` shows “Eero MCP is connected.” and rejects further sign-in attempts, including after restarts. This message confirms local setup, not live cloud availability.

For a remote server, run `ssh -N -L 8080:127.0.0.1:8080 user@server` on your computer and use the same local URLs through the encrypted tunnel. Keep `.env` and the volume private.

For a public HTTPS endpoint without opening inbound ports, follow the [Cloudflare Tunnel runbook](runbooks/cloudflare.md). The optional `compose.cloudflare.yaml` adds a connector. Publish only the MCP paths and keep `/auth` private.

### Host address and port

Both Compose files publish `127.0.0.1:8080` by default. To change the host port, add these settings to `.env` and run `docker compose up -d` again:

```dotenv
MCP_BIND=127.0.0.1
MCP_PORT=9000
```

Use the published port in browser and agent URLs, SSH forwarding and proxy upstreams. The container still listens on port 8080. **Upgrading from port 8000?** Update your Compose file before pulling the new image. Set `MCP_PORT=8000` to keep your existing URLs.

Keep `MCP_BIND` on loopback unless you isolate the service with network controls. A wider binding publishes the entire service, including `/auth`. Only OAuth mode restricts `/mcp` and discovery to the configured resource hostname.

### Browser setup behind a reverse proxy

`/auth` accepts any hostname. **Restrict it to the owner** at the network or proxy. Neither the MCP token nor Pocket ID protects setup. Anyone who can reach it before sign-in or during session recovery could connect an account.

Both forms require the browser's `Origin` to match the request scheme, hostname and port. Preserve the original `Host` (including any nonstandard port) and `Origin`. If the proxy terminates HTTPS, have it overwrite `X-Forwarded-Proto` with `https`. Uvicorn trusts these headers only from loopback (`127.0.0.1,::1`) by default.

With Caddy on the Docker host forwarding to `127.0.0.1:8080`, the container typically sees the Docker bridge gateway as its peer. Find that address for the running service:

```sh
docker inspect -f '{{range .NetworkSettings.Networks}}{{println .Gateway}}{{end}}' "$(docker compose ps -q eero-mcp)"
```

Set `FORWARDED_ALLOW_IPS` in `.env` to the proxy's address as seen by the container, for example `FORWARDED_ALLOW_IPS=172.18.0.1`. Run `docker compose up -d` to apply it. Keep the published port on loopback, trust only the actual proxy peer and recheck the address if Docker recreates the network. Do not use `*`.

If submitting returns 403, check `docker compose logs --tail 30 eero-mcp` for a matching `POST /auth` record. Before setup completes, a logged 403 means the origin was missing or did not match. After setup, the server rejects all submissions. If the request never reached the service, check the proxy's access rules.

### Update or build locally

Run `docker compose up -d --pull always` to update. If the package is private, sign in to GHCR with read access first. To pin a release, replace `:latest` in `compose.yaml` with its version, such as `:0.1.0`.

To build this checkout without pulling the published Eero image, run `docker compose -f compose.local.yaml up --build -d`. Use `docker compose -f compose.local.yaml` instead of `docker compose` for every subsequent command, including session recovery. Switching files in the same directory and Compose project keeps the same `.env`, loopback binding and credentials volume.

| Image tag | Published after checks pass |
| --- | --- |
| `develop` | Each push to `main` |
| `latest` | A stable Git tag such as `v1.2.3` |
| `1.2.3` | The same image as `latest` when `v1.2.3` is pushed |

Pull requests, other branches and prerelease tags do not publish images.

Maintainers: see [the release checklist](RELEASE.md) for versioning, image verification and GitHub Release notes.

### Local session recovery

If Eero rejects the saved session and `/auth` still shows connected, run these commands on the server to remove only the local session and reopen setup. Then sign in again at `/auth`. This keeps the volume and MCP token intact.

```sh
docker compose stop eero-mcp
docker compose run --rm --no-deps eero-mcp rm -f /app/data/session.json
docker compose up -d
```

## Connect an agent

Choose one authentication mode per server. Both modes give authorized clients read access to the **same Eero account**. Keep the browser setup above private in either mode.

### Fixed token (default)

Bearer mode accepts any hostname. Behind Caddy, use your private HTTPS URL (for example `https://mesh.example.org/mcp`) without rewriting `Host`. Restrict access at the proxy. CLI clients can omit `Origin`; if present, it must match the request scheme, hostname and port. For HTTPS termination, see [proxy setup](#browser-setup-behind-a-reverse-proxy).

Use Streamable HTTP with an `Authorization: Bearer …` header on every request. For example, with Codex put this in your user `config.toml`:

```toml
[mcp_servers.eero]
url = "http://127.0.0.1:8080/mcp"
bearer_token_env_var = "MCP_TOKEN"
```

Set `MCP_TOKEN` in the client's environment to the same value as in `.env`, then restart the client. Never put tokens or Eero sign-in details in a prompt. Only connect trusted agents: responses can include network IDs, IP addresses, node locations and configuration details. To rotate the token, change it on both sides and run `docker compose up -d`.

### Pocket ID OAuth (0.2.0 or later)

Follow the [Pocket ID v3 runbook](runbooks/pocketid.md) for the admin settings, OpenCode v2 and ChatGPT sign-in, and troubleshooting. The quick setup below assumes you already have a working Pocket ID instance.

1. Register an API in Pocket ID. Use the exact HTTPS `/mcp` URL as the resource and create a user-delegated `eero:read` permission. Restrict access to the owner or a dedicated group. Explicitly grant and save this permission for each trusted client. Leave blanket access for metadata-document clients disabled.
2. On a private LAN or VPN, proxy only `/mcp` and `/.well-known/oauth-protected-resource/mcp` for agents to the published address (default `127.0.0.1:8080`). Changing `MCP_PORT` does not change the public HTTPS resource URL. Terminate HTTPS and preserve the public Host header. Keep [browser setup](#browser-setup-behind-a-reverse-proxy) separate from agent access.
3. Replace the fixed token in `.env` with the settings below. Copy the exact `issuer` and `jwks_uri` from the provider's OpenID discovery document. Run `docker compose up -d` to recreate the service. OAuth ignores `MCP_TOKEN`. To switch back, remove the OAuth settings, set a fresh `MCP_TOKEN` and recreate the service.

```dotenv
MCP_AUTH_MODE=oauth
MCP_OAUTH_ISSUER=https://id.example.org
MCP_OAUTH_JWKS_URL=https://id.example.org/.well-known/jwks.json
MCP_OAUTH_RESOURCE=https://mesh.example.org/mcp
```

For [OpenCode v2](https://github.com/anomalyco/opencode/blob/dev/services/site/src/docs/content/mcp-servers.mdx#oauth), configure a remote server without a fixed Authorization header:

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

Run `opencode mcp auth eero`. With public client metadata support, OpenCode uses `https://opencode.ai/oauth/opencode/client.json` as its client ID. If necessary, start sign-in once to see that client in Pocket ID, save its API grant and retry. Otherwise pre-register a public client with the agent's loopback callback and set `oauth.client_id` and `oauth.redirect_uri` to the registered values. For Codex, configure the HTTPS URL without `bearer_token_env_var`, grant its own client access and run `codex mcp login eero`.

The agent discovers Pocket ID, opens passkey sign-in and consent, receives the authorization code on its own loopback callback and exchanges it with PKCE. The agent handles token storage and refresh. No callback or client secret belongs on Eero MCP. A 401 means the service needs a valid access token for this exact resource. For a 403 after login, check the delegated scope and sign in again. Signing keys are cached for five minutes; a new key ID can take 30 seconds to trigger a refresh.

To remove access, revoke the grant and refresh tokens in Pocket ID and remove the user's group access. Already issued access tokens remain usable until expiry, so choose a short lifetime. Revoke access at the proxy too if immediate cutoff is necessary.

### Verify the connection

1. Confirm the agent discovers only the read-only tools listed above.
2. Ask “Which Eero networks do I manage, and what is the status of each?” Check that the agent calls the tool and compare the answer with the Eero app. Duplicate names stay separate.
3. Ask “Which eeros are offline on Home?” using one of the listed names. Compare the locations and statuses with the app.
4. Ask “Does Eero see my laptop on Home?” To check its model or priority, provide the laptop's MAC address for Home to your trusted agent.
5. Run `docker compose up -d --force-recreate`. Ask again in a fresh conversation. You should get the list without another code.

## HTTP access logs

Run `docker compose logs --no-log-prefix -f eero-mcp` to follow requests. Each completed HTTP request writes one JSON line to stdout. For a tool call, check `outcome` as well as `status`: HTTP 200 can carry an MCP tool error.

```json
{"timestamp":"2026-12-12T21:00:00.000+00:00","request_id":"352ba8a4c0de4fdcb90aef14","method":"POST","path":"/mcp","status":200,"mcp_method":"tools/call","tool":"get_speed_tests","arguments":{"network_id":"[masked]","limit":3},"outcome":"success","duration_ms":42.1}
```

Logs show tool names, bounded result counts, cadence and valid time filters. They mask target identifiers and omit free text, unknown fields, query strings, headers, form data, tokens and response bodies. Requests rejected before dispatch have no tool outcome. Keep logs private: tool choices and timestamps can reveal activity.

## Development

Use Python 3.13+ and [uv](https://docs.astral.sh/uv/). Checks use a mocked Eero client and require no account.

```sh
uv sync --locked
uv run ruff format --check .
uv run ruff check .
uv run ty check
uv run python -m pytest
```
