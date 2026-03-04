#!/usr/bin/env python3
"""Example MCP notify bridge.

Reads alert payload JSON from stdin and sends it to Feishu webhook.
Replace this script with your real MCP client invocation when available.
"""

from __future__ import annotations

import json
import os
import sys
from urllib import request


def main() -> int:
    raw = sys.stdin.read().strip()
    if not raw:
        print("missing stdin payload", file=sys.stderr)
        return 1

    payload = json.loads(raw)
    message = payload.get("message", "")
    if not message:
        print("payload.message is required", file=sys.stderr)
        return 1

    webhook = os.getenv("FEISHU_WEBHOOK_URL", "").strip()
    if not webhook:
        print("FEISHU_WEBHOOK_URL is not set", file=sys.stderr)
        return 1

    body = json.dumps({"msg_type": "text", "content": {"text": message}}).encode("utf-8")
    req = request.Request(webhook, data=body, headers={"Content-Type": "application/json"}, method="POST")

    try:
        with request.urlopen(req, timeout=10) as resp:
            print(resp.read().decode("utf-8", errors="replace"))
    except Exception as exc:  # pylint: disable=broad-exception-caught
        print(str(exc), file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
