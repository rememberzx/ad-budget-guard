# AdBudgetGuard

AdBudgetGuard is a Meta ad account budget-runway monitor.

## Confirmed MVP Scope

- Check frequency: daily (once per day)
- Alert threshold: `remaining_days < 3`
- Remaining days formula: `balance / max(avg_daily_spend, min_spend_floor)`
- Spend basis: `spend_3d/3`, fallback to `spend_7d/7`
- `min_spend_floor`: `1`
- Notification mode: MCP-first
- Noise control: 2-hit debounce, 12h cooldown for same severity, immediate send on severity escalation

## Security

- Do not hardcode Meta/Facebook access tokens.
- Use environment variables.
- Do not commit `.env`.

## Quick Run

1. Prepare env:

```bash
cp .env.example .env
# set FEISHU_WEBHOOK_URL if using the example MCP bridge
```

2. Dry run with sample data:

```bash
python3 scripts/check_budget_and_notify.py \
  --input references/sample_accounts.json \
  --state-file .state/budget-monitor-state.json \
  --notify-provider mcp \
  --mcp-notify-command "python3 scripts/mcp_notify_bridge_example.py" \
  --dry-run
```

3. Real run with MCP notify command:

```bash
python3 scripts/check_budget_and_notify.py \
  --input references/sample_accounts.json \
  --state-file .state/budget-monitor-state.json \
  --notify-provider mcp \
  --mcp-notify-command "python3 scripts/mcp_notify_bridge_example.py"
```

## Daily Schedule Example (cron)

Run every day at 09:00 local time:

```bash
0 9 * * * cd /Users/zuoxiao/Documents/CodexProjects/ad-budget-guard && /usr/bin/python3 scripts/check_budget_and_notify.py --input references/sample_accounts.json --state-file .state/budget-monitor-state.json --notify-provider mcp --mcp-notify-command "python3 scripts/mcp_notify_bridge_example.py"
```

## Cloud Schedule (Recommended)

Use GitHub Actions to run daily at 09:00 Beijing time, even when your laptop is off.

- Workflow file: `.github/workflows/daily-budget-monitor.yml`
- Setup guide: `docs/cloud-deploy.md`
- Required GitHub secrets:
  - `META_ACCESS_TOKEN`
  - `FEISHU_WEBHOOK_URL`

## Skillized Workflow

- Skill path: `skills/meta-budget-monitor-mcp/SKILL.md`
- Payload schema for MCP channel implementer:
  `skills/meta-budget-monitor-mcp/references/notify-payload-schema.json`

## Current Structure

- `scripts/check_budget_and_notify.py`: budget check + alert decision + provider dispatch
- `scripts/mcp_notify_bridge_example.py`: example MCP bridge
- `references/sample_accounts.json`: sample input
- `skills/meta-budget-monitor-mcp`: project skill package
- `docs/product-design.md`: product design draft
