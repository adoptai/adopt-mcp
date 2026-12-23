# 0019 The repo is public: no GitHub login needed

Date: 2026-12-23

## What changed

The `adoptai/adopt-mcp` repo was made public, so installing no longer needs
a GitHub account, access or login.

- `docs/adopt-mcp.mdx`: the early-access note says the code is public; "What
  You'll Need" asks for git instead of repo access and a GitHub sign-in; the
  troubleshooting row about a GitHub password is replaced by one about git
  missing; "Next Steps" no longer offers repo access.
- `sandbox/sandbox.sh`: `install` no longer reads a GitHub token or passes
  one to git. `sandbox/README.md` drops the GitHub login requirement and the
  note about the token.

## How to check

A fresh sandbox container with no GitHub variables: clean check 6 of 6,
`install main` installed both commands, `adopt-mcp --check` answered
"Not ready" as expected. Anonymous `git ls-remote` on the repo also works.

## Reverting

Self-contained. Revert only if the repo goes private again.
