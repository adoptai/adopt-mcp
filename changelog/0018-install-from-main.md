# 0018 Install from main

Date: 2026-12-21

## What changed

Docs only. The branch was merged into `main` (PR 1), so the install no longer
needs a branch name.

- `docs/adopt-mcp.mdx`: the install command is
  `pipx install git+https://github.com/adoptai/adopt-mcp`; "From Source"
  clones the default branch; the sandbox example installs `main`. The note
  about installing from the `feat/adopt-mcp` branch is gone.
- `sandbox/README.md` and the `sandbox.sh` usage text use `main` in their
  examples.

## How to check

A second, fresh sandbox (`ADOPT_SANDBOX_NAME=adopt-mcp-sandbox-main`):
clean check 6 of 6, `install main` installed merge commit 55f7763 with both
commands, and `adopt-mcp --check` answered "Not ready" as expected.

## Reverting

Docs only. The branch-pinned command still works while the branch exists.
