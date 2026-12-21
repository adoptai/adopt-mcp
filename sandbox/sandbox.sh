#!/usr/bin/env bash
# A clean machine (a Docker container) for testing the client install of the
# Adopt MCP, following docs/adopt-mcp.mdx. See sandbox/README.md.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
NAME="${ADOPT_SANDBOX_NAME:-adopt-mcp-sandbox}"
IMAGE="adopt-mcp-sandbox:latest"
REPO="github.com/adoptai/adopt-mcp"
BIN=/home/client/.local/bin
PIPX_PY=/home/client/.local/share/pipx/venvs/adopt-mcp/bin/python

inside() { docker exec "$NAME" "$@"; }

usage() {
  sed -n 's/^# //p' <<'TXT'
# sandbox.sh <command>
#   up                     build the image and start a fresh, empty container (replaces an old one)
#   clean-check            prove nothing Adopt is preset: no program, no settings, no login
#   install <git ref>      pipx-install the MCP from that branch or tag of the private repo
#   check                  run `adopt-mcp --check` in the sandbox
#   login --api-url URL [--from-file credentials.json]
#                          run `adopt-mcp-login`; asks for the token unless --from-file is given
#   test [--workstream NAME_OR_ID]
#                          speak MCP to the installed program: reads, entity lookup, the write gate
#   mcp-config             print the config that lets Claude Code or Codex on this machine use the sandbox MCP
#   shell                  open a shell in the sandbox
#   down                   remove the container (the login saved in it goes too)
TXT
}

cmd_up() {
  docker build -q -t "$IMAGE" "$HERE" >/dev/null
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  docker run -d --name "$NAME" "$IMAGE" >/dev/null
  echo "Sandbox $NAME is up: $(inside python --version), pipx $(inside pipx --version)."
}

cmd_clean_check() {
  local bad=0
  check() { if "$@" >/dev/null 2>&1; then echo "FAIL  $DESC"; bad=1; else echo "PASS  $DESC"; fi; }
  DESC="no adopt-mcp program on the path";        check inside sh -c 'command -v adopt-mcp || command -v adopt-mcp-login'
  DESC="no adopt_mcp Python package";             check inside python -c 'import adopt_mcp'
  DESC="no settings folder (~/.config/adopt-mcp)"; check inside test -e /home/client/.config/adopt-mcp
  DESC="no ADOPT_* environment variables";        check inside sh -c 'env | grep -q "^ADOPT_"'
  DESC="no pipx packages installed";              check inside sh -c 'pipx list --short | grep -q .'
  DESC="no AI app settings (~/.claude*, ~/.codex)"; check inside sh -c 'ls -d ~/.claude ~/.claude.json ~/.codex 2>/dev/null | grep -q .'
  return $bad
}

cmd_install() {
  local ref="${1:?give a branch or tag, e.g. sandbox.sh install feat/adopt-mcp}"
  # The repo is private. The GitHub token is handed to git for this one command
  # through the environment; it is not written into the container or the image.
  local token="${GH_TOKEN:-$(gh auth token)}"
  export GIT_CONFIG_COUNT=1
  export GIT_CONFIG_KEY_0="http.https://github.com/.extraheader"
  export GIT_CONFIG_VALUE_0="Authorization: Basic $(printf 'x-access-token:%s' "$token" | base64 | tr -d '\n')"
  docker exec -e GIT_CONFIG_COUNT -e GIT_CONFIG_KEY_0 -e GIT_CONFIG_VALUE_0 "$NAME" \
    pipx install "git+https://$REPO@$ref"
  inside sh -c 'git config --global --list 2>/dev/null | grep -qi authorization' \
    && { echo "FAIL  the GitHub token was left in the sandbox"; return 1; } \
    || echo "PASS  no GitHub token left in the sandbox"
}

cmd_check() { inside "$BIN/adopt-mcp" --check; }

cmd_login() {
  local url="" file=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --api-url) url="$2"; shift 2 ;;
      --from-file) file="$2"; shift 2 ;;
      *) echo "unknown option $1" >&2; return 2 ;;
    esac
  done
  [ -n "$url" ] || { echo "give the Adopt API address: sandbox.sh login --api-url https://..." >&2; return 2; }
  if [ -n "$file" ]; then
    # Feed the saved token to the real login prompt, without showing it.
    python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["client_id"]); print(d["secret"])' "$file" \
      | docker exec -i "$NAME" "$BIN/adopt-mcp-login" --api-url "$url" 2>&1 | grep -v "GetPassWarning\|Password input may be echoed\|getpass"
  else
    docker exec -it "$NAME" "$BIN/adopt-mcp-login" --api-url "$url"
  fi
}

cmd_test() {
  # --workstream NAME_OR_ID: which client's books to read, when the login sees several.
  export SANDBOX_WORKSTREAM=""
  [ "${1:-}" = "--workstream" ] && SANDBOX_WORKSTREAM="${2:?give the client name or ID}"
  docker exec -i -e SANDBOX_WORKSTREAM "$NAME" "$PIPX_PY" - < "$HERE/protocol_check.py"
}

cmd_mcp_config() {
  cat <<JSON
{
  "mcpServers": {
    "adopt": {
      "command": "docker",
      "args": ["exec", "-i", "$NAME", "$BIN/adopt-mcp"]
    }
  }
}
JSON
}

case "${1:-}" in
  up) cmd_up ;;
  clean-check) cmd_clean_check ;;
  install) shift; cmd_install "$@" ;;
  check) cmd_check ;;
  login) shift; cmd_login "$@" ;;
  test) shift; cmd_test "$@" ;;
  mcp-config) cmd_mcp_config ;;
  shell) docker exec -it "$NAME" bash ;;
  down) docker rm -f "$NAME" >/dev/null && echo "Sandbox $NAME removed." ;;
  *) usage ;;
esac
