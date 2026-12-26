# Invoice Processing with LangChain

## Blog Post

Read the full article on DEV Community:

- [Extract Invoice Data Automatically Using LangChain](https://dev.to/aws-builders/extract-invoice-data-automatically-using-langchain-ga7)

## Demo Video

- [Watch the demo on YouTube](https://www.youtube.com/watch?v=lCVW4B7hKCc)

This project uses LangChain and OpenAI's GPT-4 Vision to process invoice images and extract structured data in JSON format.

## Features

- Process invoice images (JPG, JPEG, PNG)
- Extract structured data including:
- Invoice number and dates
- Vendor and customer information
- Line items with quantities and prices
- Totals, taxes, and payment terms
- Output structured JSON data
- Batch processing of multiple invoices

## Setup

1. Create a virtual environment:

```bash
python -m venv venv
source venv/bin/activate  # On Windows, use `venv\Scripts\activate`
```

1. Install dependencies:

```bash
pip install -r requirements.txt
```

1. Create a local `.env` file from `.env.example` and fill in real secrets (do not commit `.env`):

```bash
cp .env.example .env
```

Then set your real values, including OpenAI/MongoDB/Grafana credentials.

Example:

```dotenv
OPENAI_API_KEY=your_api_key_here
```

## Project Structure

- `src/`: Source code directory
- `main.py`: Main script for processing invoices
- `invoice_processor.py`: Invoice processing logic
- `invoice_schema.py`: JSON schema for invoice data
- `tests/`: Test files directory
- `invoices/`: Directory for invoice images to process
- `output/`: Directory for processed JSON results
- `requirements.txt`: Project dependencies
- `.env`: Environment variables (not tracked in git)

## Usage

1. Place your invoice images (JPG, JPEG, or PNG) in the `invoices` directory.

1. Run the processing script:

```bash
python src/main.py
```

1. Check the `output` directory for the processed JSON files.

## JSON Schema

The extracted data follows this structure:

```json
{
  "invoice_number": "string",
  "date": "YYYY-MM-DD",
  "vendor": {
    "name": "string",
    "address": "string",
    "contact": "string"
  },
  "customer": {
    "name": "string",
    "address": "string",
    "contact": "string"
  },
  "items": [
    {
      "description": "string",
      "quantity": "number",
      "unit_price": "number",
      "total": "number"
    }
  ],
  "subtotal": "number",
  "tax": "number",
  "total": "number",
  "currency": "string",
  "payment_terms": "string"
}
```

## Notes

- The system uses GPT-4 Vision to analyze invoice images
- Requires a valid OpenAI API key with access to GPT-4 Vision
- Processing time may vary depending on image size and complexity
- For best results, ensure invoice images are clear and well-lit

## Model Gateway (LiteLLM, optional)

[LiteLLM](https://github.com/BerriAI/litellm) sits between the backend and the model provider:

```
backend -> alias "invoice-model" -> OpenAI gpt-4o-mini
                                    (on repeated failure) -> OpenAI gpt-4o
```

1. Copy the LiteLLM variables from `.env.example` into `.env`. Generate secrets with `openssl rand -hex 24` and prefix the master key with `sk-`.
2. Start it. Keep your other compose files and put `-f docker-compose.litellm.yml` last:

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.litellm.yml up -d
   ```

3. Open `http://localhost:4000/ui` and sign in with `LITELLM_UI_USERNAME` and `LITELLM_UI_PASSWORD`.
4. To upgrade or switch models, edit `litellm/config.yaml`, then run the same compose command with `restart litellm`.

To stop using the gateway:

```bash
docker compose -f docker-compose.yml -f docker-compose.litellm.yml stop litellm litellm-postgres
docker compose -f docker-compose.yml up -d backend
```

The app's own cost estimate does not know the alias, so read costs in the LiteLLM UI.

## Invoice Chat with RAG (optional Qdrant)

`POST /chat` answers questions about the logged-in user's own invoices. The frontend page is `/chat`.

```text
question -> model picks a tool -> our code runs it -> model writes the answer
                                   |- total_spend, list_invoices, get_invoice  (MongoDB, exact)
                                   |- search_invoice_text                      (RAG: Qdrant)
```

RAG steps, in `src/chat/`:

1. Each extracted invoice becomes text chunks (`invoices.py`).
2. An embedding model turns each chunk into a vector, stored in Qdrant (`rag.py`).
3. The question is embedded too, and Qdrant returns the closest chunks of that user.
4. The chat model writes the answer from those chunks (`agent.py`).

Start it by adding the compose file to your usual command:

```bash
docker compose -f docker-compose.yml -f docker-compose.rag.yml up -d --build
```

The index is refreshed before every text search and every `RAG_SYNC_SECONDS` (default 300). Only new or changed chunks are embedded, and deleted invoices are removed.

| Setting | Default |
| --- | --- |
| `CHAT_MODEL` | `gpt-4o-mini` |
| `EMBEDDING_MODEL` | `text-embedding-3-small` |
| `RAG_SYNC_SECONDS` | `300` |
| `RAG_MIN_SCORE` | `0.2` (raise it if unrelated invoices are returned) |

With LiteLLM, the `invoice-chat` and `invoice-embedding` aliases in `litellm/config.yaml` are used.

Metrics to try in Prometheus:

- Index age: `time() - rag_last_successful_sync_timestamp_seconds`
- Retrieval p95: `histogram_quantile(0.95, sum by (le) (rate(rag_retrieval_duration_seconds_bucket[5m])))`
- Empty retrieval rate: `sum(rate(rag_retrieval_total{result="empty"}[1h])) / sum(rate(rag_retrieval_total[1h]))`

If Qdrant or the embedding API is down, text search reports that it is unavailable while totals and lists keep working. Without `docker-compose.rag.yml`, the chat works without text search.

Safety: tools are read-only, the user id comes from the login token, and totals are calculated by code. Invoice text is untrusted input, and the model can still misread or misreport, so check important numbers. Questions and matching invoice text are sent to your model provider.

Dashboard: `http://localhost:6333/dashboard`. Qdrant has no login here, so do not open the port publicly.

## Invoice Audit Agent and Skills

Ask the chat "Audit my invoices". It is the same agent, now working through several steps on its own.

| Part | What it is | Where |
| --- | --- | --- |
| Agent loop | The model picks a tool, reads the result, and decides the next step (at most 8 rounds) | `src/chat/agent.py` |
| Tools | Code that does one job exactly: `find_duplicates`, `check_totals`, `price_changes` | `src/chat/audit.py` |
| Skill | Instructions for how to do a task, loaded only when needed | `src/chat/skills/invoice-audit.md` |

The model always sees each skill's name and description, and calls `load_skill` to read the rest. To add a skill, add a `.md` file with `name` and `description` to `src/chat/skills/`.

The agent is read-only. Its checks only cover these three problems, and a finding can come from a misread invoice, so compare with the image. In Langfuse, the `invoice-chat` trace lists the steps it chose.

## Open Source Monitoring

This project supports OpenTelemetry-based tracing without requiring Langfuse.

Environment variables:

- `OTEL_ENABLED=true`
- `OTEL_SERVICE_NAME=invoice-backend`
- `OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317`
- `OTEL_EXPORTER_OTLP_INSECURE=true`

With these values set, FastAPI requests are traced and exported via OTLP/gRPC.
You can send traces to open-source backends such as Grafana Tempo, Jaeger, or SigNoz.

This repository now includes a monitoring overlay compose file at `docker-compose.monitoring.yml`.

Start core observability stack (Grafana, Prometheus, Loki, Tempo, OTel Collector, Alloy):

```bash
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml up -d
```

Enable optional MLflow tracking UI:

```bash
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml --profile mlflow up -d
```

Enable optional Langfuse stack:

```bash
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml --profile langfuse up -d
```

If the Python app runs on your host machine, use `LANGFUSE_HOST=http://127.0.0.1:3003`.
If the Python app runs in the `backend` container, use `LANGFUSE_HOST=http://langfuse:3000`.

For a runnable tracing and cost lab with a dashboard, see [monitoring/llm](monitoring/llm/README.md).
For SLOs and error budgets, see [monitoring/slo](monitoring/slo/README.md).
For a visual, step-by-step learning guide to these labs, see [docs/wiki](docs/wiki/README.md).

Useful endpoints:

- Grafana: `http://localhost:3002` (admin/admin)
- Prometheus: `http://localhost:9090`
- Loki API: `http://localhost:3100`
- Tempo API: `http://localhost:3200`
- MLflow (profile): `http://localhost:5001`
- Langfuse (profile): `http://localhost:3003`

Prebuilt dashboards are auto-provisioned in Grafana under folder `Invoice Backend`:

- `Invoice Backend - Prometheus Overview`
- `Invoice Backend - Loki Logs`
- `Invoice Backend - Tempo Traces`
- `Invoice Backend - AI Workload`
- `Invoice Backend - MongoDB Overview`
- `Invoice Backend - AI Platform Logs`
- `Invoice Backend - App Use Cases`

Note on traces: the Tempo dashboard includes trace pipeline health/throughput panels. Full trace drill-down is done in Grafana Explore using the Tempo datasource.

Baseline alert rules are also provisioned in Grafana folder `Invoice Backend`:

- `Backend Down`
- `High 5xx Error Rate`
- `AI Error Rate High`
- `AI p95 Latency High`
- `MongoDB Exporter Down`
- `MongoDB Connections High`

If Grafana is already running, reload to pick up new dashboards:

```bash
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml up -d --force-recreate grafana
```

Alert rules are loaded from:

- `monitoring/grafana/provisioning/alerting/invoice-alert-rules.yml`

## Current Stack

### Application Layer

- FastAPI backend (Python)
- LangChain + OpenAI model integration for invoice extraction
- MongoDB for metadata and invoice result storage

### Observability Layer

- OpenTelemetry SDK in backend (`src/core/observability.py`)
- OpenTelemetry Collector for telemetry routing
- Grafana Tempo for traces
- Prometheus for metrics
- Grafana Loki for logs
- Grafana Alloy for Docker log collection and forwarding
- Grafana for dashboards and correlation

### Optional AI Product Observability

- Langfuse for prompt/trace/token/cost analytics (profile: `langfuse`)
- MLflow tracking server for experiment/run logging (profile: `mlflow`)

### AI Workload Metrics

The backend now emits AI-specific Prometheus metrics from the LangChain invoice flow:

- `ai_requests_total{model,status}`
- `ai_errors_total{model,error_type}`
- `ai_tokens_total{model,token_type}` where `token_type` is `prompt`, `completion`, or `total`
- `ai_request_duration_seconds{model,status}`
- `ai_tokens_per_request{model,status}`
- `ai_cost_usd_total{model}` (estimated from token prices)
- `ai_parse_failures_total{model,reason}`

Optional cost model env vars (defaults are set for `gpt-4o`):

- `AI_PRICE_GPT4O_INPUT_PER_1M`
- `AI_PRICE_GPT4O_OUTPUT_PER_1M`

Suggested PromQL queries for Grafana panels:

```promql
sum(increase(ai_tokens_total{token_type="total"}[1h])) by (model)
```

```promql
sum(rate(ai_requests_total{status="success"}[5m])) by (model)
```

```promql
sum(rate(ai_errors_total[5m])) by (model, error_type)
```

```promql
histogram_quantile(0.95, sum(rate(ai_request_duration_seconds_bucket[5m])) by (le, model))
```

### Application Use-Case Metrics

The backend now emits route and business workflow metrics for end-to-end workload visibility:

- `app_route_requests_total{route,method,status_class}`
- `app_route_request_duration_seconds{route,method,status_class}`
- `invoice_processing_total{stage,status,file_type}`
- `invoice_processing_duration_seconds{stage,status,file_type}`
- `supplier_match_total{status}`
- `supplier_match_items_total{match}`

### MongoDB Metrics

MongoDB is now scraped through `mongodb-exporter` and visualized in Grafana.

Key metrics include:

- `mongodb_up`
- `mongodb_ss_connections`
- `mongodb_ss_opcounters`
- `mongodb_ss_mem_resident_mb`

### Runtime / Delivery

- Docker Compose (`docker-compose.yml` + `docker-compose.monitoring.yml`)
- Local secret management through `.env` (gitignored) and `.env.example`

## Architecture Diagram

```mermaid
flowchart LR
  U[User / Client] --> FE[Frontend App :3000]
  U --> BE[FastAPI Backend :8000]

  BE --> OAI[OpenAI API]
  BE --> DB[(MongoDB)]

  BE -->|OTLP traces| OTel[OpenTelemetry Collector]
  OTel --> Tempo[Tempo]

  BE -->|/metrics| Prom[Prometheus]
  MDBX[MongoDB Exporter] -->|/metrics| Prom
  DB --> MDBX

  Prom -->|Evaluate rules| Alerts[Grafana Alerting]

  Alloy[Grafana Alloy] -->|Container logs| Loki[Loki]
  Docker[(Docker Engine)] --> Alloy

  Grafana[Grafana :3002] --> Tempo
  Grafana --> Prom
  Grafana --> Loki
  Grafana --> Alerts

  subgraph Optional Profiles
    MLF[MLflow :5001]
    LF[Langfuse :3003]
    LFP[(Langfuse Postgres)]
    LFC[(Langfuse ClickHouse)]
    LFR[(Langfuse Redis)]
    LFM[(Langfuse MinIO)]
    LF --> LFP
    LF --> LFC
    LF --> LFR
    LF --> LFM
  end

  Alloy -->|optional profile logs| MLF
  Alloy -->|optional profile logs| LF
```

## Observability Source Map

Use this as the single source of truth for where each signal comes from.

| What you see | Primary UI | Data source/backend | How it is produced |
| --- | --- | --- | --- |
| API request rate, latency, error %, process/mongo stats, AI token/cost counters | Grafana dashboards | Prometheus | Backend `/metrics`, mongodb-exporter, collector metrics |
| Application and platform logs | Grafana dashboards | Loki | Docker logs forwarded by Alloy |
| Distributed traces for backend requests | Grafana Explore/Tempo dashboard | Tempo | OTEL spans exported from backend -> OTEL collector -> Tempo |
| AI traces, users, sessions, scores (`invoice_parse_valid`, `totals_consistency`, etc.) | Langfuse UI | Langfuse | Langfuse SDK calls from backend |

Important distinction:

- OTEL is the telemetry instrumentation/pipeline.
- Tempo is the trace storage and query backend used by Grafana.
- Langfuse is a separate AI observability system (trace semantics, user/session context, quality scoring).

## Dashboard Data Source Legend

Each provisioned Grafana dashboard now contains a `Data Source Legend` text panel that states:

- whether panels come from Prometheus, Loki, or Tempo
- that Langfuse traces/scores are viewed in Langfuse UI

Dashboards updated with legend panel:

- `Invoice Backend - Prometheus Overview`
- `Invoice Backend - Loki Logs`
- `Invoice Backend - Tempo Traces`
- `Invoice Backend - MongoDB Overview`
- `Invoice Backend - AI Workload`
- `Invoice Backend - App Use Cases`
- `Invoice Backend - AI Platform Logs`

## End-to-End Validation Runbook

Use this exact flow after deployment changes.

1. Start stack

```bash
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml --profile langfuse up -d
```

1. Rebuild backend when code or dependencies change

```bash
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml --profile langfuse up -d --build --force-recreate backend
```

1. Verify backend Langfuse env wiring

```bash
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml --profile langfuse exec -T backend /bin/sh -lc "env | grep '^LANGFUSE'"
```

1. Trigger one invoice upload (`POST /upload`).

1. Confirm backend logs

- `Langfuse enabled`
- no traceback during upload

1. Confirm in UIs

- Grafana: metrics/logs/trace pipeline panels update
- Langfuse: new `invoice-extraction` trace appears with scores and metadata

### Expected Langfuse Scores

- `invoice_parse_valid`
- `invoice_extraction_success`
- `totals_consistency`
- `required_fields_completeness`
- `pii_redaction_applied`

## Troubleshooting Flow

```mermaid
flowchart TD
  A[No data in observability UI] --> B{Which UI is missing data?}

  B -->|Grafana metrics| C[Check Prometheus target health and /metrics exposure]
  B -->|Grafana logs| D[Check Alloy and Loki labels/queries]
  B -->|Grafana traces| E[Check OTEL backend env and collector -> Tempo path]
  B -->|Langfuse| F[Check LANGFUSE env keys in backend and backend runtime logs]

  C --> G[Run upload and verify metrics increase]
  D --> H[Run upload and verify backend logs appear in Loki panel]
  E --> I[Verify collector accepted/exported spans in Tempo dashboard]
  F --> J[Verify Langfuse trace created and scores attached]

  G --> K[Resolved]
  H --> K
  I --> K
  J --> K
```

## Runtime Data Paths

```mermaid
flowchart LR
  subgraph App
    BE[Backend FastAPI]
  end

  BE -->|/metrics| PR[Prometheus]
  BE -->|OTLP spans| OC[OTEL Collector]
  BE -->|Langfuse SDK traces/scores| LF[Langfuse]
  BE -->|stdout/stderr logs| AL[Alloy]

  OC --> TP[Tempo]
  AL --> LK[Loki]

  GF[Grafana] --> PR
  GF --> TP
  GF --> LK
```

## Notes for Operators

- The old import check `from langfuse.langchain import CallbackHandler` is not required for this implementation.
- Current backend integration uses direct Langfuse SDK APIs with compatibility fallbacks for older/newer SDK variants.
- Keep real secrets only in local/server `.env`; never commit them.

## Monitoring Stack Summary

- FastAPI app metrics via `/metrics` endpoint
- AI workload metrics from LangChain flow (`ai_requests_total`, `ai_errors_total`, token and latency metrics)
- OpenTelemetry traces from backend to Tempo through OTel Collector
- Container logs from Docker to Loki via Grafana Alloy
- MongoDB internal metrics via mongodb-exporter to Prometheus
- Grafana dashboards for backend, AI workload, traces, logs, MongoDB, and AI platform logs
- Grafana-managed alert rules for availability, error rate, latency, and MongoDB health
- Optional profiles:
- `mlflow` for experiment tracking
- `langfuse` for AI product observability stack

## Public Repository Security Notes

- Do not commit real secrets (API keys, DB passwords, tokens) into tracked files.
- Keep real values only in local `.env` (already gitignored).
- Use `.env.example` as a template with placeholder values only.
- Rotate any credential that was previously committed.
- Restrict database/network exposure in production (prefer internal network access only).

## Production Readiness Checklist

This repository is great for learning and can be evolved toward production.

Recommended hardening steps:

- Replace all placeholder secrets in local `.env` with strong values.
- Remove public host port exposure for internal services in production (`mongodb`, `loki`, `tempo`, `prometheus`, `minio`) unless required.
- Add persistent backups for MongoDB, Grafana, Prometheus, Loki, and Langfuse stores.
- Configure Grafana contact points and notification policies (Slack, email, PagerDuty, or webhook).
- Add TLS and authentication in front of Grafana, Prometheus, and MLflow if they are externally reachable.
- Use managed object storage (or hardened MinIO) for Langfuse artifacts.
- Set resource limits/requests and retention policies per component.
- Add synthetic checks and business-level SLIs for critical invoice APIs.

## Run Test

```bash
python -m unittest discover -s .
```
