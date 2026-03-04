---
name: meta-budget-monitor-mcp
description: Run daily Meta ad budget runway checks and send depletion alerts through an MCP notification bridge command. Use when users ask for budget monitoring with debounce/cooldown/escalation and MCP-based notification delivery.
---

# Meta Budget Monitor MCP

Use this skill for daily Meta budget runway monitoring where notification delivery must go through MCP.

## When to Use

- User asks for Meta ad account balance runway monitoring.
- Notification channel should be handled by MCP (not hardcoded webhook in monitor logic).
- User wants anti-noise alert rules (debounce/cooldown/escalation).

## Inputs

Account snapshot JSON with fields:

- `account_id`
- `account_name`
- `balance`
- `spend_3d`
- `spend_7d`
- `currency`

See `references/sample_accounts.json`.

## Execution

1. Validate input schema and ensure no access token appears in files or logs.
2. Run monitor script in dry-run first.
3. If result is expected, run real notification with MCP bridge command.

Commands:

```bash
python3 scripts/check_budget_and_notify.py \
  --input references/sample_accounts.json \
  --state-file .state/budget-monitor-state.json \
  --notify-provider mcp \
  --mcp-notify-command "python3 scripts/mcp_notify_bridge_example.py" \
  --dry-run
```

```bash
python3 scripts/check_budget_and_notify.py \
  --input references/sample_accounts.json \
  --state-file .state/budget-monitor-state.json \
  --notify-provider mcp \
  --mcp-notify-command "python3 scripts/mcp_notify_bridge_example.py"
```

## Alert Policy

- Threshold: `remaining_days < 3`
- Severity:
  - `P1`: `<1`
  - `P2`: `>=1 and <2`
  - `P3`: `>=2 and <3`
- Debounce: 2 consecutive hits required
- Cooldown: same severity suppressed within 12 hours
- Escalation: immediate send when severity worsens

## Resources

- `scripts/check_budget_and_notify.py`: monitor engine + decision logic + MCP dispatch
- `scripts/mcp_notify_bridge_example.py`: example bridge from monitor payload to downstream notify endpoint
- `references/notify-payload-schema.json`: payload contract for MCP channel implementers
