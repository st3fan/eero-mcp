![Pixel art of two mesh routers linked to a chat assistant on a vintage computer at sunset.](assets/pixel-mesh.webp)

[![Checks](https://github.com/st3fan/eero-mcp/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/st3fan/eero-mcp/actions/workflows/checks.yml) [![Latest release](https://img.shields.io/github/v/release/st3fan/eero-mcp)](https://github.com/st3fan/eero-mcp/releases/latest) [![Docker image](https://img.shields.io/badge/ghcr.io-eero--mcp-2496ED?logo=docker&logoColor=white)](https://github.com/st3fan/eero-mcp/pkgs/container/eero-mcp)

**Eero MCP** is a self-hosted Model Context Protocol server that lets you ask an AI assistant about your Eero home network. Find out which devices are connected, whether an eero is offline, or how much data your laptop used yesterday. Your assistant can read network information without changing settings or seeing your Eero credentials.

## Project Status

Eero MCP is under active development. To request a feature, suggest an improvement or report a bug, start a conversation in [GitHub Discussions](https://github.com/st3fan/eero-mcp/discussions). Please keep credentials, private network details and security vulnerabilities out of public posts.

## Security

**Eero MCP is read-only. Your Eero credentials are not.**

Eero MCP saves your Eero Cloud API session credentials in `/app/data/session.json` inside the persistent `credentials` Docker volume. Anyone who can read that file may be able to change your network settings directly through the Eero Cloud APIs.

- Restrict access to the Docker host, the `credentials` volume and its backups. Don't mount the volume in other containers.
- Keep your MCP bearer token and `.env` file private.
- Only allow the owner to reach `/auth`. Neither the MCP bearer token nor OAuth protects this setup page.
- Use HTTPS for remote connections to the MCP server.
- Connect only assistants you trust. Your AI provider may receive device names, IP addresses and usage statistics.

## Setup

Save this as `docker-compose.yaml` or paste it into the stack editor in Arcane or Portainer:

```yaml
services:
  eero-mcp:
    image: ghcr.io/st3fan/eero-mcp:latest
    ports:
      - "127.0.0.1:8080:8080"
    environment:
      MCP_TOKEN: ${MCP_TOKEN:?Set MCP_TOKEN}
    volumes:
      - credentials:/app/data

volumes:
  credentials:
```

Generate a bearer token with `openssl rand -hex 32`. Paste it after `=` in a private `.env` file next to `docker-compose.yaml`, or set `MCP_TOKEN` in your stack's environment variables.

```dotenv
MCP_TOKEN=
```

Run `docker compose up -d` or deploy the stack. The server listens only on the Docker host's loopback address. If Docker runs on another machine, run `ssh -N -L 8080:127.0.0.1:8080 user@server` on your computer and leave it running.

### Connect to the Eero Cloud APIs

1. Open [http://127.0.0.1:8080/auth](http://127.0.0.1:8080/auth) in your browser.
2. Enter the email address on your Eero account and select **Send code**.
3. Enter the one-time code Eero emails you and select **Verify code**.

The page confirms **Eero MCP is connected.** The server saves your Eero session in the `credentials` volume and reuses it after restarts. Keep `/auth` private. Your assistant only needs the bearer token, never your Eero sign-in code.

### Connect OpenCode v2

Add this server to `~/.config/opencode/opencode.json`. If you already have `mcp.servers`, add just the `eero` entry.

```json
{
  "mcp": {
    "servers": {
      "eero": {
        "type": "remote",
        "url": "http://127.0.0.1:8080/mcp",
        "oauth": false,
        "headers": { "Authorization": "Bearer {env:MCP_TOKEN}" }
      }
    }
  }
}
```

Set `MCP_TOKEN` in the shell where you run OpenCode to the same value as the stack. If you have the `.env` file locally, run this from its directory:

```sh
export MCP_TOKEN="$(sed -n 's/^MCP_TOKEN=//p' .env)"
opencode mcp list
```

If OpenCode was already running, run `opencode service restart` so it picks up the token. Discovery can take a few seconds. Run `opencode mcp list` again and look for `✓ eero  connected`.

Start OpenCode from the same shell and ask, “Which devices are on my Wi-Fi?”

For [Cloudflare Tunnel](runbooks/cloudflare.md) or [Pocket ID OAuth](runbooks/pocketid.md), use the [full Compose file](compose.yaml) instead of the minimal example above.
