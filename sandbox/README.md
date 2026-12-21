# Sandbox: test the client install on a clean machine

A Docker container that holds only what the install page asks a client to
have (Python 3.11+, git, pipx). No Adopt code, no settings, no login. Use it
to prove that the steps in `docs/adopt-mcp.mdx` work from nothing.

Needs Docker and, for the private repo, a GitHub login on the host (`gh auth
login`). Run from the repo root:

```bash
sandbox/sandbox.sh up                         # fresh, empty container
sandbox/sandbox.sh clean-check                # proves nothing is preset
sandbox/sandbox.sh install feat/adopt-mcp     # pipx install from a branch or tag
sandbox/sandbox.sh check                      # "Not ready": no address, no login
sandbox/sandbox.sh login --api-url https://<your Adopt API address>
sandbox/sandbox.sh check                      # "Ready."
sandbox/sandbox.sh test --workstream "<client name>"
```

`login` asks for the token's client ID and secret, as a client would type
them. `--from-file <credentials.json>` feeds a saved token instead.

`test` starts the installed `adopt-mcp` inside the sandbox and speaks MCP to
it, as an AI app does. It checks the server's name and logo, the tool list,
the login, that several clients with none named are refused and listed, a
read with the entity found by itself, and that a change is refused while
writes are off. `--workstream` is only needed when the login sees several
clients.

## Use it from Claude Code or Codex

`sandbox/sandbox.sh mcp-config` prints a config that points an AI app on this
machine at the MCP inside the sandbox. For a one-off Claude Code run:

```bash
sandbox/sandbox.sh mcp-config > /tmp/sandbox-mcp.json
claude -p "Using the adopt MCP, who am I logged in as?" \
  --mcp-config /tmp/sandbox-mcp.json --strict-mcp-config --allowedTools "mcp__adopt"
```

## Good to know

- The container keeps running until `sandbox/sandbox.sh down`. After a Docker
  restart, bring it back with `docker start adopt-mcp-sandbox`.
- The login is saved inside the container (readable by its user only) and is
  removed with it.
- The GitHub token is passed to git for the install command only. It is not
  written into the container or the image; `install` checks that.
- `up` always replaces the container, so each run starts from nothing.
