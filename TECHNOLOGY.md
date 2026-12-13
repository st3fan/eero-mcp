# Technology

## Service and access

- Build a self-hosted, read-only MCP service in fully typed, async Python 3.13 or newer. Use the [official MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) with Streamable HTTP and the async [eero-api client](https://github.com/fulviofreitas/eero-api).
- Check each tool against the [Eero client docs](https://eero-api-docs.pages.dev). Expose reads such as listing networks and checking status. Exclude settings changes, actions and arbitrary API calls.
- Authenticate every MCP request. Default to a fixed bearer token and deny access if unset, empty or incorrect. Alternatively, accept only signed Pocket ID OAuth access tokens for this resource with a human subject and `eero:read`. Both modes serve the same owner's Eero account.
- Bind Compose to loopback by default. Allow any hostname for `/auth`, require same-origin form submissions and lock setup after sign-in. Operators must restrict setup to the owner through the network or reverse proxy.
- Serve the Eero sign-in page on the same server using Starlette and server-rendered HTML without a JavaScript framework. Keep sign-in out of MCP. Ask for an email address, then verify the one-time passcode Eero sends before saving credentials. `/auth` and `/mcp` are suggested paths.
- Store verified Eero credentials in a local file on a persistent Docker volume so they survive container replacement. Keep credentials, tokens and passcodes out of logs and MCP results.

## Packaging and deployment

- Distribute source through GitHub and optional prebuilt images through GitHub Container Registry. After checks pass, use official Docker Actions to publish `develop` from `main` and both `X.Y.Z` and `latest` from a stable `vX.Y.Z` tag. Publishing does not deploy the service.
- Keep local Docker builds available without requiring access to the published image. Run with Docker Compose on a user-managed server and configure the service through environment variables.

## Development and checks

- Use uv for dependencies and commands, Ruff for formatting and linting, and ty for type checking. Reserve comments and docstrings for code that needs explanation.
- Keep pytest coverage small and focused on MCP: check bearer authentication, read-only tool discovery and a representative tool call with a mocked Eero client. Rely on eero-api for detailed client testing. Do not require a live Eero account.
- Run Ruff, ty and the focused pytest suite in GitHub Actions.
