# 0015 Client install page for the docs site

Date: 2026-12-21

## What changed

New file `docs/adopt-mcp.mdx`: the client-facing page for docs.adopt.ai
(Mintlify format). Not published; the docs site lives in another repo.

It covers: what you need, install with pipx, create a personal token, log in,
add it to Claude Code, Claude Desktop, Codex or Gemini CLI, try it, the
settings, choosing the books and the company, allowing changes, what it can
do, how it works, and troubleshooting.

Brought in line with the sandbox run (changelog 0014):

- The install command names the `feat/adopt-mcp` branch, which is what works
  today, and says git must be signed in to GitHub and Python must be 3.11+.
- `adopt-mcp --check` is shown answering `Not ready` before login.
- Says which assistant was tested (Claude Code) and which were not.
- Says what happens when the login sees several clients' books.
- Corrects the environment claim: Claude Code passes the terminal's
  environment to the MCP, so an exported `ADOPT_MCP_ALLOW_WRITES` turns
  changes on. Adds a warning and a troubleshooting row.
- Adds "Test the Install on a Clean Machine", pointing at `sandbox/`.

## Not verified

- The page was not rendered in Mintlify after these edits; its tags, tables
  and code blocks were checked by script only.
- The path to the token page (Settings, Profile, Personal Tokens) and the
  Claude Desktop, Codex and Gemini entries are untested.
- The API address is a placeholder.

## Reverting

Self-contained: removes the page.
