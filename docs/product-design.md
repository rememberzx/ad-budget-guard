# AdBudgetGuard Product Design (MVP)

## 1) Product Positioning

AdBudgetGuard monitors Meta ad accounts and sends early warnings when account balance is likely to run out soon.

Core alert rule (MVP):

- Trigger alert when `remaining_days < 3`
- `remaining_days = account_balance / avg_daily_spend`

## 2) Target Users

- Media buyers managing multiple ad accounts
- Small teams without 24/7 budget monitoring
- Operators who need actionable alerts, not raw dashboards

## 3) MVP Scope

Included:

- Connect Meta account(s) via access token
- Pull account spend and balance on schedule (hourly)
- Calculate remaining usable days
- Alert via WeCom/Slack/Email (at least one channel in MVP)
- Basic dashboard for account health and alert history

Not included in MVP:

- Auto top-up
- Cross-platform ads (Google/TikTok)
- AI recommendation for campaign-level optimization

## 4) Key Metrics

- Alert timeliness: time between threshold crossing and notification
- Alert precision: ratio of valid alerts (not false due to temporary data lag)
- Coverage: % of active accounts monitored successfully
- Reliability: scheduled jobs success rate

## 5) Functional Requirements

### FR-1 Account Connection

- User provides Meta token through secure settings
- System validates token and reads accessible ad accounts
- Never display full token in UI/logs

### FR-2 Budget Data Collection

- Poll account balance and spend hourly
- Use account-local timezone for daily spend windows
- Retry transient failures with backoff

### FR-3 Remaining Days Estimation

Default formula:

- `avg_daily_spend = spend_last_3d / 3`
- if last 3 days spend is too low, fallback to `spend_last_7d / 7`
- if spend is near 0, mark as `insufficient_data` and skip depletion alert

Final value:

- `remaining_days = balance / max(avg_daily_spend, min_spend_floor)`

Recommended `min_spend_floor` for MVP: 1 (account currency unit) to avoid divide-by-zero.

### FR-4 Alert Rules

Severity levels:

- P1: `remaining_days < 1`
- P2: `1 <= remaining_days < 2`
- P3: `2 <= remaining_days < 3`

Noise control:

- Debounce: only alert if condition holds in 2 consecutive checks
- Cooldown: same severity per account no more than once every 12 hours
- Escalation: send immediately when severity worsens (e.g., P3 -> P2)

### FR-5 Notification Content

Each alert message should include:

- account name + account id
- current balance
- avg daily spend basis (3d or 7d)
- estimated remaining days
- severity level and timestamp
- direct link to account detail page

### FR-6 Dashboard

- Account list with status chips: Healthy / Warning / Critical / Data Issue
- Sort by `remaining_days` ascending
- Account detail with trend: balance, spend, and alert timeline

### FR-7 Audit & Logs

- Store each check result and each sent alert
- Provide traceability for “why this alert was sent”

## 6) Non-Functional Requirements

- Availability target (MVP): 99% for scheduled checks
- Data freshness target: <= 90 minutes
- Security:
  - token encrypted at rest
  - no secret in plaintext logs
  - role-based access for settings

## 7) System Design (MVP)

Components:

1. `Scheduler` (hourly trigger)
2. `Meta Connector` (API auth + data pull)
3. `Budget Engine` (remaining days calculation)
4. `Alert Engine` (threshold, debounce, cooldown)
5. `Notifier` (Slack/WeCom/Email)
6. `Web Console` (status + history)
7. `Database` (accounts, snapshots, alerts, channels)

High-level flow:

1. Scheduler picks enabled accounts
2. Connector fetches balance + spend windows
3. Budget Engine computes `remaining_days`
4. Alert Engine decides send/skip
5. Notifier sends messages and stores delivery result
6. Dashboard shows current and historical states

## 8) Data Model (Minimal)

### `ad_accounts`

- `id`
- `platform_account_id`
- `name`
- `timezone`
- `currency`
- `status`

### `budget_snapshots`

- `id`
- `ad_account_id`
- `captured_at`
- `balance`
- `spend_3d`
- `spend_7d`
- `avg_daily_spend`
- `remaining_days`
- `state` (healthy/warn/critical/insufficient_data)

### `alerts`

- `id`
- `ad_account_id`
- `severity`
- `triggered_at`
- `remaining_days`
- `status` (sent/failed/suppressed)
- `reason`

### `notification_channels`

- `id`
- `type` (slack/wecom/email)
- `config_encrypted`
- `enabled`

## 9) API Sketch (Internal)

- `POST /api/meta/connect`
- `GET /api/accounts`
- `GET /api/accounts/:id/snapshots?range=7d`
- `GET /api/alerts?accountId=&severity=`
- `POST /api/channels`
- `POST /api/checks/run-now` (manual trigger)

## 10) Rollout Plan

Phase 1 (1 week):

- single token
- account-level monitoring
- one notification channel
- threshold alert `<3 days`

Phase 2 (1-2 weeks):

- multi-user access control
- richer trends and false-positive handling
- alert routing by account owner

Phase 3:

- cross-platform budget monitoring
- predictive depletion with weekday seasonality

## 11) Risks & Mitigations

- API lag can create false alerts
  - Mitigation: debounce + two-check confirmation
- Token expiration breaks monitoring
  - Mitigation: proactive token health check and expiry reminders
- Spend volatility causes unstable estimates
  - Mitigation: adaptive window (3d/7d) and confidence flag

## 12) Acceptance Criteria (MVP)

- For a test account with simulated depletion, system sends alert within one polling cycle after confirmed `<3 days`
- Repeated alerts are suppressed by cooldown unless severity escalates
- Dashboard shows latest state for all connected accounts
- Token and channel secrets are not exposed in logs or UI

