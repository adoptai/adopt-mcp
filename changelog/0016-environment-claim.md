# 0016 Correct the claim about shell environment variables

Date: 2026-12-21

## What changed

Docs and comments only; no behaviour change.

- The README said MCP clients do not pass the shell environment to the
  server. That is wrong for Claude Code: it passes its terminal's environment
  to stdio servers. Checked by exporting `ADOPT_API_URL` in a shell and
  starting Claude Code there; the server saw it.
- The README now says so, and warns that an exported
  `ADOPT_MCP_ALLOW_WRITES=1` turns writes on for a Claude Code session
  started from that terminal.
- Script comments now say "the MCP SDK client", which is the client that
  passes only a safe default environment.

Codex, Gemini CLI and Claude Desktop were not checked.

## Reverting

Self-contained. Reverting restores the wrong claim.
