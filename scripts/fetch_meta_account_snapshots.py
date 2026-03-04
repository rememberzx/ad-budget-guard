#!/usr/bin/env python3
"""Fetch Meta ad account snapshots for budget monitoring."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import urlencode
from urllib.request import urlopen

API_BASE = "https://graph.facebook.com/v23.0"
UTC = timezone.utc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch Meta ad account snapshots")
    parser.add_argument("--output", required=True, help="Output JSON path")
    parser.add_argument("--token", default=os.getenv("META_ACCESS_TOKEN", ""), help="Meta access token")
    parser.add_argument("--limit", type=int, default=200, help="Max ad accounts to read")
    parser.add_argument("--include-disabled", action="store_true", help="Include disabled accounts")
    return parser.parse_args()


def graph_get(path: str, params: Dict[str, Any]) -> Dict[str, Any]:
    query = urlencode(params)
    url = f"{API_BASE}{path}?{query}"
    with urlopen(url, timeout=30) as resp:
        body = resp.read().decode("utf-8", errors="replace")
    data = json.loads(body)
    if "error" in data:
        message = data["error"].get("message", "graph api error")
        code = data["error"].get("code", "")
        raise RuntimeError(f"Graph API error code={code}: {message}")
    return data


def fetch_accounts(token: str, limit: int) -> List[Dict[str, Any]]:
    fields = "id,account_id,name,currency,account_status,balance"
    data = graph_get(
        "/me/adaccounts",
        {
            "fields": fields,
            "limit": limit,
            "access_token": token,
        },
    )
    return data.get("data", [])


def fetch_spend(token: str, account_id: str, date_preset: str) -> float:
    data = graph_get(
        f"/act_{account_id}/insights",
        {
            "fields": "spend",
            "date_preset": date_preset,
            "level": "account",
            "access_token": token,
        },
    )
    rows = data.get("data", [])
    if not rows:
        return 0.0
    return float(rows[0].get("spend", 0.0))


def normalize_balance(raw_balance: Any) -> float:
    if raw_balance in (None, ""):
        return 0.0
    # Meta often returns balance in minor units (e.g., cents).
    value = float(raw_balance)
    if abs(value) >= 1000 and float(int(value)) == value:
        return value / 100.0
    return value


def main() -> int:
    args = parse_args()
    if not args.token:
        print("META_ACCESS_TOKEN is required", file=sys.stderr)
        return 1

    accounts = fetch_accounts(args.token, args.limit)
    snapshots: List[Dict[str, Any]] = []

    for acc in accounts:
        status = int(acc.get("account_status", 0))
        if not args.include_disabled and status not in (1, 201):
            continue

        account_id = str(acc.get("account_id") or "").strip()
        if not account_id:
            continue

        spend_3d = fetch_spend(args.token, account_id, "last_3d")
        spend_7d = fetch_spend(args.token, account_id, "last_7d")

        snapshots.append(
            {
                "account_id": f"act_{account_id}",
                "account_name": str(acc.get("name") or account_id),
                "balance": round(normalize_balance(acc.get("balance")), 2),
                "spend_3d": round(spend_3d, 2),
                "spend_7d": round(spend_7d, 2),
                "currency": str(acc.get("currency") or "UNKNOWN"),
                "fetched_at_utc": datetime.now(UTC).isoformat(),
            }
        )

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snapshots, ensure_ascii=True, indent=2), encoding="utf-8")

    print(f"fetched_accounts={len(snapshots)} output={out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
