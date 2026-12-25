# LLM tracing and cost monitoring

Every invoice extraction becomes a Langfuse trace with model, latency, token usage, cost, error type,
user, session, prompt version and quality scores. Invoice output is PII-redacted before it is sent.

Files: [instrumentation](../../src/invoice_processor.py),
[dashboard](../grafana/dashboards/llm-cost-latency.json), [demo](demo.py).

## Run the lab

[demo.py](demo.py) runs the real `InvoiceProcessor` against a fake OpenAI endpoint, so it needs no
API key and no real data. **Latency, token counts and failures are invented.** Run from the repository root:

```bash
export GRAFANA_ADMIN_PASSWORD=slo-lab MONGO_INITDB_ROOT_USERNAME=lab MONGO_INITDB_ROOT_PASSWORD=slo-lab
llm() {
  docker compose --env-file /dev/null -p slo-lab -f docker-compose.yml \
    -f docker-compose.monitoring.yml -f monitoring/llm/docker-compose.llm-lab.yml \
    --profile langfuse --profile llm-demo "$@"
}

docker network create invoice-shared-network  # once
llm up -d langfuse grafana
llm run --rm --build llm-demo                 # 40 traces; repeat for more
llm down -v                                   # deletes the lab data
```

- Langfuse: <http://localhost:3003> (`lab@example.com` / `llm-lab-password`)
- Dashboard: <http://localhost:3002/d/llm-cost-latency> (`admin` / `slo-lab`)

These are throwaway lab credentials; do not reuse them.

Langfuse v2 has no custom dashboards, so Grafana queries its Postgres database directly. That is simple
for a lab, but it depends on Langfuse's internal schema, which can change on upgrade.

To test with real calls, set `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` for the
backend. `INVOICE_MODEL` selects the model (default `gpt-4o`).

## What you can and cannot see

Traces show **behavior**: what was called, how long it took, how many tokens it used and whether it failed.
They do not show **correctness**: a fast, cheap, successful trace can still return the wrong total.

- The quality scores are heuristics (required fields present, totals add up). Consistent but wrong values
  pass them. Measuring accuracy needs labelled examples.
- Cost is an estimate from the price table in [ai_observability.py](../../src/core/ai_observability.py),
  not the provider's bill. Check prices are current (override gpt-4o with `AI_PRICE_GPT4O_INPUT_PER_1M`
  and `AI_PRICE_GPT4O_OUTPUT_PER_1M`).
- Failed calls have no usage from the provider. Langfuse shows a tiny guessed token count for them,
  and the cost panels exclude them.
- Retries inside the OpenAI client are not separate traces; they only show up as extra latency.
- Errors record the exception type only, because messages can contain invoice content.
- User ID and file name are sent unredacted. Treat Langfuse as a store holding personal data.

## Screenshots

Add yours to `screenshots/`: the dashboard, one successful trace and one failed trace.
