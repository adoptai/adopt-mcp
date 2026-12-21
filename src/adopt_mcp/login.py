"""`adopt-mcp-login`: save a personal access token for the MCP server.

Prompts for the client ID and secret (the secret is not echoed), checks them
against the Adopt API, and writes them to the credentials file with mode 600.
"""
from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys

from .client import AdoptClient, AdoptError
from .config import ConfigError, ConfigValidator, Settings, credentials_path, save_credentials


async def _check(settings: Settings) -> dict:
    client = AdoptClient(settings)
    try:
        await client.token()
        return await client.post("/v1/users/validate-token")
    finally:
        await client.aclose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", default=os.environ.get("ADOPT_API_URL"),
                        help="Address of the Adopt API to use (or set ADOPT_API_URL). Required: there is no default.")
    parser.add_argument("--workstream-id")
    parser.add_argument("--entity-id")
    args = parser.parse_args(argv)

    if not args.api_url:
        print("Give the Adopt API address: adopt-mcp-login --api-url https://<your Adopt API>", file=sys.stderr)
        return 2

    client_id = input("Client ID: ").strip()
    secret = getpass.getpass("Secret (hidden): ").strip()
    if not client_id or not secret:
        print("Both the client ID and the secret are required.", file=sys.stderr)
        return 2

    settings = Settings(api_url=args.api_url.rstrip("/"), client_id=client_id, secret=secret)
    try:
        ConfigValidator(settings).require()
        who = asyncio.run(_check(settings))
    except ConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except AdoptError as exc:
        print(f"Could not log in: {exc}", file=sys.stderr)
        return 1

    payload = {"api_url": settings.api_url, "client_id": client_id, "secret": secret}
    if args.workstream_id:
        payload["workstream_id"] = args.workstream_id
    if args.entity_id:
        payload["entity_id"] = args.entity_id
    path = credentials_path()
    save_credentials(path, payload)
    print(f"Logged in as {who.get('user_email') or who.get('user_id')} (org {who.get('org_id')}).")
    print(f"Saved to {path} (readable by you only).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
