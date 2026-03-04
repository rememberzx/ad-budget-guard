# Cloud Deployment (GitHub Actions)

This project can run daily in GitHub Actions so alerts still work when your local machine is off.

## 1) Push code to GitHub

Create a repository and push this project.

## 2) Configure repository secrets

In `Settings -> Secrets and variables -> Actions`, add:

- `META_ACCESS_TOKEN`: your Meta access token
- `FEISHU_WEBHOOK_URL`: your Feishu bot webhook URL

## 3) Workflow schedule

Workflow file: `.github/workflows/daily-budget-monitor.yml`

- Runs at `01:00 UTC` every day (`09:00` Beijing time).
- Can also be triggered manually with `Run workflow`.

## 4) State persistence

The workflow persists `.state/budget-monitor-state.json` via Actions cache.
This keeps debounce/cooldown behavior across daily runs.

## 5) Verify

- Open `Actions` tab in GitHub.
- Run `Daily Budget Monitor` manually once.
- Confirm log lines and Feishu alert delivery when threshold is hit.
