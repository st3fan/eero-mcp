# Technology

## Service and access

- Build a self-hosted, read-only MCP service in fully typed, async Python 3.13 or newer. Use the [official MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) with Streamable HTTP and the async [eero-api client](https://github.com/fulviofreitas/eero-api).
- Check each tool against the [Eero client docs](https://eero-api-docs.pages.dev). Expose reads such as listing networks and checking status. Exclude settings changes, actions and arbitrary API calls.
- Require a bearer token on every MCP request. Deny access if the environment variable is unset or empty, or the supplied token is missing or incorrect.
- Serve the Eero sign-in page on the same server using Starlette and server-rendered HTML without a JavaScript framework. Keep sign-in out of MCP. Ask for an email address, then verify the one-time passcode Eero sends before saving credentials. `/auth` and `/mcp` are suggested paths.
- Store verified Eero credentials in a local file on a persistent Docker volume so they survive container replacement. Keep credentials, tokens and passcodes out of logs and MCP results.

## Packaging and deployment

- Distribute the source through GitHub. Build the Docker image locally and run it with Docker Compose on a user-managed server. Configure the service through environment variables. No container registry is required.

## Development and checks

- Use uv for dependencies and commands, Ruff for formatting and linting, and ty for type checking. Reserve comments and docstrings for code that needs explanation.
- Keep pytest coverage small and focused on MCP: check bearer authentication, read-only tool discovery and a representative tool call with a mocked Eero client. Rely on eero-api for detailed client testing. Do not require a live Eero account.
- Run Ruff, ty and the focused pytest suite in GitHub Actions.
