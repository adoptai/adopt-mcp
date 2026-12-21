# 0014 Sandbox: a clean machine to test the client install

Date: 2026-12-21

## What changed

New folder `sandbox/` (no change to the MCP itself):

- `Dockerfile`: Python 3.12, git and pipx, a plain user, nothing from Adopt.
- `sandbox.sh`: `up`, `clean-check`, `install <ref>`, `check`, `login`,
  `test`, `mcp-config`, `shell`, `down`.
- `protocol_check.py`: starts the installed `adopt-mcp` and speaks MCP to it.
- `README.md`: how to run it.

## Result of the first run (2026-12-21, staging, before merging)

1. Clean check: 6 of 6. No program, package, settings, env vars or app config.
2. `pipx install git+https://github.com/adoptai/adopt-mcp@feat/adopt-mcp`
   installed commit 1a924f5 with both commands. No GitHub token left behind.
3. `adopt-mcp --check` before login: "Not ready", naming the API address and
   the login. Nothing was assumed.
4. `adopt-mcp-login --api-url <staging API>`: logged in, file saved mode 600.
5. `adopt-mcp --check`: "Ready", writes off.
6. Protocol check: 11 of 11, including "45 clients and none named: refused
   and listed", AR open $5,281.52 with the entity found by itself, and a
   change refused.
7. Claude Code on the host, using only the sandbox MCP: connected, chose the
   client from the list, 5 tool calls, correct answer.

Not covered: Codex and Gemini (not installed here), Windows, Python 3.11,
production, and a client without GitHub access to the private repo.

## Reverting

Self-contained: removes the folder. Also run `sandbox/sandbox.sh down` first.
