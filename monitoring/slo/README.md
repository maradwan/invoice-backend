# SLOs and error budgets

| SLI | Definition | SLO (30 days) | Error budget |
| --- | --- | --- | --- |
| Availability | requests that do not return 5xx | 99.5% | 0.5% (about 3h36m of full outage) |
| Latency | requests answered within 3s (p95 < 3s) | 95% | 5% |

Health checks and `/metrics` are excluded. 4xx responses count as good: they are client errors.

**Burn rate** = observed bad ratio / error budget. At 1x the budget lasts exactly 30 days.

| Alert | Condition | Meaning | Action |
| --- | --- | --- | --- |
| Fast burn | over 14.4x in both 1h and 5m | 2% of the budget gone in 1h | page |
| Slow burn | over 6x in both 6h and 30m | 5% of the budget gone in 6h | ticket |

The long window shows the problem is significant; the short one shows it is still happening.

Files: [rules](../slo-rules.yml), [alerts](../grafana/provisioning/alerting/slo-burn-alerts.yml),
[dashboard](../grafana/dashboards/slo-error-budget.json).

## Run the lab

The demo replaces the backend with [demo_app.py](demo_app.py), so it needs no OpenAI key and no real data.
It listens on port 8010. Run from the repository root:

```bash
export GRAFANA_ADMIN_PASSWORD=slo-lab MONGO_INITDB_ROOT_USERNAME=lab MONGO_INITDB_ROOT_PASSWORD=slo-lab
slo() {
  docker compose --env-file /dev/null -p slo-lab -f docker-compose.yml \
    -f docker-compose.monitoring.yml -f monitoring/slo/docker-compose.slo-demo.yml "$@"
}

docker network create invoice-shared-network  # once
slo up -d --build backend prometheus grafana
bash monitoring/slo/traffic.sh 0 0 300        # healthy baseline
bash monitoring/slo/traffic.sh 0.2 0 600      # availability burns at up to 40x
bash monitoring/slo/traffic.sh 0 0.9 1200     # latency burns at up to 18x
slo down -v
```

- Dashboard: <http://localhost:3002/d/invoice-slo> (`admin` / `slo-lab`)
- Alerts: <http://localhost:3002/alerting/list>

The 1h window includes your healthy baseline, so an alert takes a few minutes of failures to fire.
With only minutes of history, the 30d budget figure reflects just that period.

Test the recording rules:

```bash
docker run --rm -v "$PWD/monitoring:/m" -w /m/slo --entrypoint promtool prom/prometheus:v2.54.1 test rules slo-rules.test.yml
```

## When the error budget is exhausted

Stop feature releases to this service and ship only reliability fixes and security patches until the
30-day budget is positive again. Review which incidents spent the budget, write a postmortem for the
largest, and give its action items priority over new work. Tell stakeholders what is paused, why, and
when it will be reviewed. If the budget is regularly exhausted while users are content, revisit the SLO
with the product owner instead of silently ignoring it.

## Limits

- One latency target covers all routes. LLM-backed `/upload` is far slower than CRUD routes and would
  get its own SLO in production.
- Metrics come from the app itself, so requests that never reach it (app down) are not counted.
  The `Backend Down` alert covers that case.

## Screenshots

Add yours to `screenshots/`: the healthy dashboard, the dashboard during a burn, and the firing alert.
