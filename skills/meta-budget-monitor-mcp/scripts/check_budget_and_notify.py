#!/usr/bin/env python3
"""Daily Meta ad account budget runway check with pluggable notification providers."""

from __future__ import annotations

import argparse
import json
import math
import os
import shlex
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib import request
from zoneinfo import ZoneInfo


UTC = timezone.utc
BJ_TZ = ZoneInfo("Asia/Shanghai")


@dataclass
class AccountSnapshot:
    account_id: str
    account_name: str
    balance: float
    spend_3d: float
    spend_7d: float
    currency: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check ad account budget runway and optionally notify.")
    parser.add_argument("--input", required=True, help="Path to account snapshot JSON file.")
    parser.add_argument("--state-file", required=True, help="Path to persisted alert state JSON file.")
    parser.add_argument("--threshold-days", type=float, default=3.0, help="Alert when remaining days is below this value.")
    parser.add_argument("--min-spend-floor", type=float, default=1.0, help="Minimum daily spend floor.")
    parser.add_argument("--cooldown-hours", type=float, default=12.0, help="Cooldown for repeated same-severity alerts.")
    parser.add_argument("--debounce-hits", type=int, default=2, help="Consecutive hit count required before alerting.")
    parser.add_argument("--topup-days", type=float, default=7.0, help="Top-up suggestion target days.")

    parser.add_argument(
        "--notify-provider",
        choices=["mcp", "feishu-webhook"],
        default=os.getenv("NOTIFY_PROVIDER", "mcp"),
        help="Notification provider. Defaults to mcp.",
    )
    parser.add_argument(
        "--mcp-notify-command",
        default=os.getenv("MCP_NOTIFY_COMMAND", ""),
        help="Shell command to invoke MCP notification bridge; receives JSON payload on stdin.",
    )
    parser.add_argument(
        "--feishu-webhook",
        default=os.getenv("FEISHU_WEBHOOK_URL", ""),
        help="Feishu bot webhook URL (used only in feishu-webhook provider mode).",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print alerts without sending notifications.")
    return parser.parse_args()


def load_snapshots(path: Path) -> list[AccountSnapshot]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Input JSON must be a list of account objects")

    snapshots: list[AccountSnapshot] = []
    for row in data:
        snapshots.append(
            AccountSnapshot(
                account_id=str(row["account_id"]),
                account_name=str(row.get("account_name") or row.get("name") or row["account_id"]),
                balance=float(row["balance"]),
                spend_3d=float(row["spend_3d"]),
                spend_7d=float(row["spend_7d"]),
                currency=str(row.get("currency", "")) or "UNKNOWN",
            )
        )
    return snapshots


def load_state(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"accounts": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(path: Path, state: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=True, indent=2, sort_keys=True), encoding="utf-8")


def pick_avg_daily_spend(spend_3d: float, spend_7d: float) -> Tuple[float, str, bool]:
    if spend_3d > 0:
        return spend_3d / 3.0, "3d", False
    if spend_7d > 0:
        return spend_7d / 7.0, "7d", False
    return 0.0, "none", True


def to_severity(remaining_days: float, threshold_days: float) -> Optional[str]:
    if remaining_days >= threshold_days:
        return None
    if remaining_days < 1:
        return "P1"
    if remaining_days < 2:
        return "P2"
    return "P3"


def severity_rank(severity: Optional[str]) -> int:
    if severity == "P1":
        return 3
    if severity == "P2":
        return 2
    if severity == "P3":
        return 1
    return 0


def parse_iso8601(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    return datetime.fromisoformat(ts)


def format_account_alert_text(
    snapshot: AccountSnapshot,
    basis: str,
    avg_daily_spend: float,
    remaining_days: float,
    severity: str,
    now: datetime,
    threshold_days: float,
    topup_days: float,
) -> str:
    checked_at_bj = now.astimezone(BJ_TZ).strftime("%Y-%m-%d %H:%M:%S")
    suggested_topup = max(avg_daily_spend * topup_days - snapshot.balance, 0.0)
    return (
        f"【Meta预算预警｜{severity}】\n"
        f"账户：{snapshot.account_name}（{snapshot.account_id}）\n"
        f"余额：{snapshot.balance:.2f} {snapshot.currency}\n"
        f"日均消耗（{basis}）：{avg_daily_spend:.2f} {snapshot.currency}\n"
        f"预计可支撑：{remaining_days:.2f} 天\n"
        f"阈值：< {threshold_days:.2f} 天\n"
        f"建议充值金额（{topup_days:.0f}天覆盖）：{suggested_topup:.2f} {snapshot.currency}\n"
        f"检测时间：{checked_at_bj}（北京时间）"
    )


def build_alert_payload(
    snapshot: AccountSnapshot,
    basis: str,
    avg_daily_spend: float,
    remaining_days: float,
    severity: str,
    now: datetime,
    threshold_days: float,
    topup_days: float,
) -> Dict[str, Any]:
    suggested_topup = max(avg_daily_spend * topup_days - snapshot.balance, 0.0)
    return {
        "event_type": "meta_budget_alert",
        "severity": severity,
        "checked_at_utc": now.isoformat(),
        "checked_at_bjt": now.astimezone(BJ_TZ).isoformat(),
        "account": {
            "id": snapshot.account_id,
            "name": snapshot.account_name,
            "currency": snapshot.currency,
            "balance": round(snapshot.balance, 2),
        },
        "metrics": {
            "avg_daily_spend": round(avg_daily_spend, 2),
            "spend_basis": basis,
            "remaining_days": round(remaining_days, 2),
            "threshold_days": round(threshold_days, 2),
            "suggested_topup_amount": round(suggested_topup, 2),
            "suggested_topup_days": round(topup_days, 2),
        },
        "message": format_account_alert_text(
            snapshot, basis, avg_daily_spend, remaining_days, severity, now, threshold_days, topup_days
        ),
    }


def send_feishu(webhook: str, message: str) -> Tuple[bool, str]:
    payload = json.dumps({"msg_type": "text", "content": {"text": message}}).encode("utf-8")
    req = request.Request(webhook, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode("utf-8", errors="replace")
        return True, body
    except Exception as exc:  # pylint: disable=broad-exception-caught
        return False, str(exc)


def send_via_mcp(command: str, payload: Dict[str, Any]) -> Tuple[bool, str]:
    if not command.strip():
        return False, "missing_mcp_notify_command"
    try:
        result = subprocess.run(
            shlex.split(command),
            input=json.dumps(payload, ensure_ascii=True),
            text=True,
            capture_output=True,
            check=False,
            timeout=20,
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        return False, str(exc)

    if result.returncode != 0:
        stderr = result.stderr.strip() or "mcp notify command failed"
        return False, stderr

    stdout = result.stdout.strip() or "ok"
    return True, stdout


def dispatch_notification(args: argparse.Namespace, payload: Dict[str, Any]) -> Tuple[bool, str]:
    if args.notify_provider == "mcp":
        return send_via_mcp(args.mcp_notify_command, payload)
    if args.notify_provider == "feishu-webhook":
        if not args.feishu_webhook:
            return False, "missing_feishu_webhook"
        return send_feishu(args.feishu_webhook, payload["message"])
    return False, f"unsupported_notify_provider={args.notify_provider}"


def main() -> int:
    args = parse_args()
    now = datetime.now(UTC)

    snapshots = load_snapshots(Path(args.input))
    state = load_state(Path(args.state_file))
    state.setdefault("accounts", {})

    sent_count = 0
    skip_count = 0

    for snap in snapshots:
        account_state = state["accounts"].setdefault(snap.account_id, {})

        avg_daily_spend, basis, insufficient = pick_avg_daily_spend(snap.spend_3d, snap.spend_7d)
        if insufficient:
            account_state["consecutive_hits"] = 0
            account_state["last_observed_severity"] = None
            print(f"[{snap.account_id}] skipped: insufficient_data (spend_3d and spend_7d are 0)")
            continue

        effective_daily_spend = max(avg_daily_spend, args.min_spend_floor)
        remaining_days = snap.balance / effective_daily_spend
        if not math.isfinite(remaining_days):
            account_state["consecutive_hits"] = 0
            account_state["last_observed_severity"] = None
            print(f"[{snap.account_id}] skipped: non-finite remaining_days")
            continue

        severity = to_severity(remaining_days, args.threshold_days)

        if severity is None:
            account_state["consecutive_hits"] = 0
            account_state["last_observed_severity"] = None
            print(f"[{snap.account_id}] healthy: remaining_days={remaining_days:.2f}")
            continue

        consecutive_hits = int(account_state.get("consecutive_hits", 0)) + 1
        account_state["consecutive_hits"] = consecutive_hits
        account_state["last_observed_severity"] = severity

        last_sent_severity = account_state.get("last_sent_severity")
        last_sent_at = parse_iso8601(account_state.get("last_sent_at"))

        worsening = severity_rank(severity) > severity_rank(last_sent_severity)
        cooldown_expired = True
        if last_sent_at is not None:
            cooldown_expired = now - last_sent_at >= timedelta(hours=args.cooldown_hours)

        should_send = False
        reason = ""

        if worsening and last_sent_severity is not None:
            should_send = True
            reason = "severity_escalated"
        elif consecutive_hits >= max(args.debounce_hits, 1):
            if last_sent_severity != severity:
                should_send = True
                reason = "severity_changed_after_debounce"
            elif cooldown_expired:
                should_send = True
                reason = "same_severity_cooldown_expired"
            else:
                should_send = False
                reason = "same_severity_in_cooldown"
        else:
            reason = "debounce_waiting_for_second_hit"

        if not should_send:
            skip_count += 1
            print(
                f"[{snap.account_id}] suppressed: severity={severity} remaining_days={remaining_days:.2f} "
                f"hits={consecutive_hits} reason={reason}"
            )
            continue

        payload = build_alert_payload(
            snap,
            basis,
            effective_daily_spend,
            remaining_days,
            severity,
            now,
            args.threshold_days,
            args.topup_days,
        )

        if args.dry_run:
            ok, detail = True, "dry_run"
        else:
            ok, detail = dispatch_notification(args, payload)

        if ok:
            account_state["last_sent_severity"] = severity
            account_state["last_sent_at"] = now.isoformat()
            sent_count += 1
            print(
                f"[{snap.account_id}] alert_sent: severity={severity} remaining_days={remaining_days:.2f} "
                f"provider={args.notify_provider} reason={reason} detail={detail}"
            )
        else:
            print(
                f"[{snap.account_id}] alert_failed: severity={severity} remaining_days={remaining_days:.2f} "
                f"provider={args.notify_provider} reason={reason} error={detail}"
            )

    save_state(Path(args.state_file), state)
    print(f"summary: sent={sent_count} suppressed={skip_count} total_accounts={len(snapshots)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
