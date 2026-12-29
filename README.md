# RepairFlow AI

Text-simulated Voice AI Agent for confirming tomorrow's home appliance repair visits, built for the Shramii AI/ML internship assignment by Sumit Karkhile.

![Agent flow](docs/architecture.png)

## 1. Project Overview

RepairFlow AI simulates outbound confirmation calls for **10 booked visits**, **3 technicians**, and a **4-customer waiting list** using mock data only. It confirms appointments, cancels or reschedules visits, collects appliance details in English, Hindi, or Hinglish, answers supported FAQ questions from a local price/policy file, allocates freed slots from the waiting list, and routes urgent or unresolved cases to a human coordinator.

## 2. Problem Statement

Technicians waste time reaching locked or unready homes. The goal is to confirm each visit a day ahead, capture the appliance problem, address landmark, and exact time slot, handle edge cases safely (invalid keys, no answer, vague times, burning smell, unknown repair cost, opt-out), and prevent double booking.

## 3. Architecture

A compiled LangGraph `StateGraph` connects four explicit nodes:

1. `calling_agent`: checks persisted opt-out and visit status, presents the DTMF menu (`1` confirm, `2` cancel, `3` reschedule), records invalid keys and no-answer events, and routes to details or decision.
2. `detail_agent`: extracts customer replies into a validated Pydantic `Details` object (English, Hindi, Hinglish), tracks mixed language across turns, and retrieves grounded FAQ evidence with source IDs.
3. `decision_agent`: applies deterministic scheduling rules — urgency and opt-out take priority, exact slot availability is checked, freed slots are assigned to eligible waiting-list entries in priority order, and every decision records a one-line reason.
4. `human_handoff`: queues urgent, unknown-FAQ, ambiguous, and opt-out cases for coordinator review without silently cancelling the original booking.

See `docs/architecture.pdf` for the flow diagram and `docs/integration-design.pdf` for the one-page booking-platform integration design.

## 4. Technology Stack

- Python 3.12+ (tested locally on Python 3.13.2; Dockerfile uses `python:3.12-slim`)
- LangGraph (`1.3.6`) & LangChain (`1.7.1`, `langchain-openai==1.8.11`)
- Pydantic (`2.14.4`) for structured schemas
- LangSmith (`0.18.3`) for optional run tracing
- PostgreSQL (`psycopg[binary]==3.3.11`, Docker `postgres:16`)
- MongoDB (`pymongo==4.20.3`, Docker `mongo:7`)
- Streamlit (`1.69.0`) dashboard
- pytest (`9.2.0`)
- Docker Compose

## 5. Repository Structure

```text
app.py                          Streamlit dispatch console
repairflow/
  config.py                     Environment variable validation (no secret logging)
  models.py                     Pydantic schemas (Details, CallRequest) and SLOTS
  seed.py                       Mock fixture: 10 visits, 3 technicians, 4 waitlist
  scenarios.py                  8 mandatory assignment scenarios
  extraction.py                 Deterministic rules + optional LangChain LLM extractor
  rag.py                        Lexical FAQ/price retriever with exact source checks
  scheduler.py                  Deterministic booking, slot summary, and FIFO waitlist
  graph.py                      LangGraph state machine and RepairFlow runner
  storage.py                    MemoryStore and transactional PostgresStore + outbox
  batch.py                      10-visit mock batch runner
  cli.py                        CLI runner (--all, --batch, --case, --schedule, --audit)
data/
  faq.json                      Mock FAQ and basic cleaning price list
  training.jsonl                10 bilingual Hindi/English/Hinglish JSONL examples
sql/
  schema.sql                    PostgreSQL tables, partial unique indexes, final_schedule view
  demo_queries.sql              Tomorrow's schedule, open slots, responses, waitlist, outbox
  mongo_queries.js              Sample call document and human-handoff MongoDB queries
scripts/
  trace_demo.py                 Real LangSmith success + intentional failure trace script
tests/
  test_flow.py                  Unit, policy, concurrency, RAG, security, and env tests
  test_ui.py                    Streamlit AppTest dashboard verification
  test_postgres_optional.py     Optional PG/outbox tests (REPAIRFLOW_TEST_PG=1)
docs/                           Architecture PDF/PNG, integration design, test logs, Q&A
Dockerfile / compose.yaml       Local persistent container stack
```

## 6. Installation Steps

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

On Linux/macOS, activate with `source .venv/bin/activate` and use `cp .env.example .env`.

## 7. Environment Configuration

All settings live in `.env` (never commit `.env`):

- `REPAIRFLOW_STORAGE`: `memory` (default) or `postgres`.
- `REPAIRFLOW_LLM`: `rules` (default, offline) or `llm` (requires `OPENAI_API_KEY`).
- `DATABASE_URL` / `MONGO_URL` / `MONGO_DB`: connection strings for persistent mode.
- `OPENAI_MODEL` / `OPENAI_BASE_URL`: optional OpenAI-compatible model configuration.
- `LANGSMITH_TRACING` / `LANGSMITH_API_KEY` / `LANGSMITH_PROJECT`: optional tracing.

`repairflow/config.py` validates these variables at startup without printing secret values.

## 8. Offline Execution (Default)

Run the Streamlit UI without API keys or Docker:

```powershell
python -m streamlit run app.py
```

Open `http://localhost:8501`.

Run CLI checks and tests:

```powershell
python -m repairflow.cli --all
python -m repairflow.cli --batch
python -m pytest -q
```

## 9. Docker Execution

Make sure Docker Desktop is running, then start PostgreSQL, MongoDB, and the app:

```powershell
docker compose up --build -d
docker compose logs -f app
```

`compose.yaml` overrides `REPAIRFLOW_STORAGE=postgres` and database URLs for the app container, and marks `.env` optional (`required: false`). Reset disposable mock volumes with `docker compose down -v`.

## 10. PostgreSQL and MongoDB Usage

- **PostgreSQL** (`sql/schema.sql`) stores `customers`, `technicians`, `visits`, `waiting_list`, `call_runs`, `call_responses`, `audit_outbox`, and the `final_schedule` view. These records require relational integrity, joins, atomic transactions, and unique constraints:
  - Partial unique index `one_technician_slot` prevents two active visits for the same `(technician_id, service_date, slot)` while keeping cancelled history.
  - Partial unique index `one_customer_visit` prevents duplicate active visits for the same customer on a date.
  - `audit_outbox` stores `attempts` and `last_error` for durable retry delivery.
- **MongoDB** stores `call_audits` documents keyed by `_id = request_id` containing variable-length transcripts, extracted JSON, RAG evidence, decision logs, and `handoff` (indexed as `handoff_lookup`).
- Demo queries are in `sql/demo_queries.sql` and `sql/mongo_queries.js`.

```powershell
docker compose exec postgres psql -U repairflow -d repairflow
# Run queries from sql/demo_queries.sql

docker compose exec mongo mongosh repairflow
# Run queries from sql/mongo_queries.js

docker compose exec app python -m repairflow.cli --flush-outbox
```

## 11. LangGraph Workflow

Edges: `START -> calling_agent`, conditional to `detail_agent` or `decision_agent`, `detail_agent -> decision_agent`, conditional to `human_handoff` (when `handoff=True`) or `END`. Scheduling executes strictly inside `decision_agent` via `repairflow/scheduler.py`.

## 12. RAG Implementation

`repairflow/rag.py` loads `data/faq.json` as LangChain `Document` objects (inspection fee, cancellation policy, payment methods, warranty, service hours, basic filter cleaning charge). Phrase-level lexical retrieval attaches stable source IDs (`FAQ-01`..`FAQ-05`, `PRICE-01`). In `llm` mode, retrieved text is passed to a structured generation prompt and accepted only if it matches the exact source sentence and ID. Generic repair-cost questions (including `"How much will the repair cost?"`) are blocked from guessing a price, explain that cost depends on diagnosis/parts/labour, and route to a human coordinator.

## 13. Sample Structured JSON

```json
{
  "intent": "reschedule",
  "appliance_problem": "पानी लीक",
  "landmark": "मंदिर",
  "preferred_slot": "16:00-18:00",
  "vague_time": false,
  "language": "hi",
  "question": null,
  "urgent": false,
  "opt_out": false,
  "clarification_needed": []
}
```

See `data/training.jsonl` for all 10 validated bilingual examples (5 English, 4 Hindi, 1 mixed Hinglish). No model fine-tuning is performed.

## 14. Test Results

Verified locally on Windows (Python 3.13.2) and Docker Desktop (`postgres:16`, `mongo:7`, Streamlit `app`):

- **8/8 mandatory scenarios passed** (`docs/test-results.md`, `docs/test-results.jsonl`).
- **37 passed, 0 skipped** in `pytest` with `REPAIRFLOW_TEST_LIVE_PG=1` (`docs/pytest-results.txt`, `docs/postgres-test-results.txt`).
- **10/10 batch simulation** persisted end-to-end through PostgreSQL (`final_schedule`: 11 active visits, 1 open slot, 17 `call_responses`, 0 pending outbox rows) and MongoDB (`call_audits`: 10 documents, 5 `handoff: true`).
- Genuine live outputs saved in `docs/live-sql-output.txt` and `docs/live-mongo-output.txt`.

## 15. LangSmith Traces

Verified on AWS US (`LANGSMITH_ENDPOINT=https://aws.api.smith.langchain.com`, project `repairflow-ai`):

- **Successful trace** (`calling_agent`, `detail_agent`, `ChatPromptTemplate`, `ChatOpenAI`, `PydanticToolsParser`, `decision_agent`): https://aws.smith.langchain.com/public/185adaca-94fd-4c31-9705-e421a5c1f641/r
- **Failed trace** (intentional `RuntimeError` inside `decision_agent` before scheduling/commit): https://aws.smith.langchain.com/public/7275c28b-8a94-4e64-b01e-7bec8e9c9b9f/r

To reproduce with your own account, configure `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`, and (if non-US GCP) `LANGSMITH_ENDPOINT` in `.env`, then run `python -m scripts.trace_demo`.

## 16. Known Limitations

- **Live integrations verified:** Google Gemini (`gemini-3.5-flash-lite` via OpenAI-compatible endpoint) structured extraction and grounded RAG (`docs/live-gemini-verification.json`), Docker Compose PostgreSQL 16 + MongoDB 7 (`docs/live-sql-output.txt`, `docs/live-mongo-output.txt`), and both real LangSmith traces on AWS US (`docs/langsmith-traces.json`).
- Simulated text/DTMF turns per run; no live PSTN calls or streaming STT/TTS.
- Lexical retrieval rather than multilingual embeddings (appropriate for the 6-item FAQ).
- Global PostgreSQL advisory lock (`pg_advisory_xact_lock(719381)`) serializes writes for simplicity.
- Human handoff records an audit queue rather than sending live notifications.

## 17. Future Improvements

- Signed telephony webhooks (Twilio/Exotel) and a consent-aware retry worker.
- Partitioned locking by `(service_date, technician_id)` and optimistic version checks.
- Persistent LangGraph checkpointer for multi-call continuations.
- Coordinator resolution UI and multilingual semantic search if the FAQ grows.
- Live verification of Docker Compose, PostgreSQL/MongoDB queries, LLM mode, and LangSmith traces before final submission.
