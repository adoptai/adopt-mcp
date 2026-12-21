# 0017 Install page: concrete examples for choosing books and company

Date: 2026-12-21

## What changed

`docs/adopt-mcp.mdx` only.

- Removed the settings snippet that showed `ADOPT_WORKSTREAM_ID=<workstream-id>`
  with no context. It read like a required step; the setting is optional.
- "Choosing the Books and the Company" now walks through three cases with
  made-up names and IDs: one set of books and one company (set nothing); an
  accounting firm with several clients (name the client, or save a default);
  one client with two companies (name the company, or save a default).
- Each case shows the message the tool returns, a sample request, and, where
  a default helps, the full configuration for Claude Code, Claude Desktop and
  Codex with a filled-in ID.
- Says how to find the real IDs ("List my clients on Adopt with their IDs")
  and that a saved company is only used for its own client's books.

Rendered in a local Mintlify preview after the change: no errors.

Still a placeholder: the Adopt API address, which is not known yet.

## Reverting

Docs only.
