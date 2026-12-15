![Pixel art of two mesh routers linked to a chat assistant on a vintage computer at sunset.](assets/pixel-mesh.webp)

[![Checks](https://github.com/st3fan/eero-mcp/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/st3fan/eero-mcp/actions/workflows/checks.yml) [![Latest release](https://img.shields.io/github/v/release/st3fan/eero-mcp)](https://github.com/st3fan/eero-mcp/releases/latest) [![Docker image](https://img.shields.io/badge/ghcr.io-eero--mcp-2496ED?logo=docker&logoColor=white)](https://github.com/st3fan/eero-mcp/pkgs/container/eero-mcp)

**Eero MCP** is a self-hosted Model Context Protocol server that lets you ask an AI assistant about your Eero home network. Find out which devices are connected, whether an eero is offline, or how much data your laptop used yesterday. Your assistant can read network information without changing settings or seeing your Eero credentials.

## Setup

On the machine where you run your assistant, create a private bearer token and start the server with Docker Compose:

```sh
git clone https://github.com/st3fan/eero-mcp.git
cd eero-mcp
(umask 077; set -C; printf 'MCP_TOKEN=%s\n' "$(openssl rand -hex 32)" > .env)
docker compose up -d
```

Open [Eero sign-in](http://127.0.0.1:8080/auth) and enter your email address and the one-time code from Eero. The server saves your session locally. Keep `/auth` and `.env` private.

For **OpenCode v2**, add this server to `~/.config/opencode/opencode.json`. If you already have `mcp.servers`, add just the `eero` entry.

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

From the `eero-mcp` directory, load the token and check the connection:

```sh
export MCP_TOKEN="$(sed -n 's/^MCP_TOKEN=//p' .env)"
opencode mcp list
```

If OpenCode was already running, run `opencode service restart` so it picks up the token. Discovery can take a few seconds. Run `opencode mcp list` again and look for `✓ eero  connected`.

Start OpenCode from the same shell and ask, “Which devices are on my Wi-Fi?”

For remote access, see [Cloudflare Tunnel](runbooks/cloudflare.md). To use OAuth instead of a fixed token, see [Pocket ID](runbooks/pocketid.md).
