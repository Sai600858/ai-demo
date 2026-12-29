# Verification Record

## Verified Live (Windows, Python 3.13.2 + Docker Desktop 29.6.2)

- **Docker Compose stack** (`compose.yaml`): `postgres:16` (healthy), `mongo:7` (healthy), and `ai-demo-app` (Streamlit on `http://localhost:8501`, `/_stcore/health` returned `200 ok`).
- **Full automated test suite** (`REPAIRFLOW_TEST_LIVE_PG=1 python -m pytest tests -q`): **37 passed, 0 skipped, 0 failed** (`docs/pytest-results.txt`).
- **Live PostgreSQL + MongoDB integration tests** (`docs/postgres-test-results.txt`): **3 passed** against real Docker `postgres:16` and `mongo:7` using an isolated `repairflow_test` database:
  - `test_postgres_transactions_and_outbox` — synthetic failure rollback, cancel + FIFO waitlist (`WL-W01`), idempotent replay, partial unique index `UniqueViolation` on double booking, urgent handoff persisted to MongoDB.
  - `test_postgres_concurrent_reschedules` — 3 concurrent threads competing for 2 open `16:00-18:00` slots → exactly 2 `rescheduled`, 1 `slot_full`.
  - `test_postgres_audit_retry` — MongoDB outage leaves row queued in `audit_outbox` (`attempts=1`, `last_error=ConnectionError`, `delivered_at IS NULL`); retry delivers idempotently (`attempts=2`, `last_error=NULL`).
- **Live 10-visit batch through Docker app -> PostgreSQL -> outbox -> MongoDB**:
  - 7 PostgreSQL tables + `final_schedule` view confirmed (`docs/live-sql-output.txt`).
  - `final_schedule` returned 11 active visits (`V01` confirmed, `V02` cancelled → `WL-W01`, `V03` Hindi rescheduled → `WL-W03`, `V04`–`V07` pending, `V08`–`V10` human_review); 1 open slot (`T02`, `16:00-18:00`); 17 `call_responses` rows (including Hindi UTF-8, `invalid_key`, `no_answer`); 0 undelivered `audit_outbox` rows.
  - MongoDB `call_audits` returned 10 documents, `handoff_lookup` index verified, `V08` urgent document inspected, and `{handoff: true}` returned all 5 handoffs (`V06`–`V10`) (`docs/live-mongo-output.txt`).
- **8/8 mandatory scenarios passed** (`docs/test-results.jsonl`) and **10/10 batch simulation** completed (`docs/batch-results.json`).
- **Live Streamlit dashboard** verified in browser at `http://localhost:8501`: confirmed `PostgreSQL + MongoDB` mode, all 4 tabs, schedule/open-slots/waitlist tables, audit filter (`5` handoff documents), and `8/8` passing test suite tab.
  - Follow-up usability polish applied in `app.py`: clarified metric labels (`Active visits`, `Confirmed`, `Pending`, `Needs review`, `Open slots`, `Waitlist`) with tooltips distinguishing `human_review` visits (3) from `handoff=true` audit records (5, which include clarifications).
- **Security scan**: zero hardcoded API keys or `eval`/`exec` calls; `.env` is absent and excluded in `.gitignore`.

## Blocked by Account / Key Permissions (Not Verified Live)

- **LangSmith traces**: Attempted real execution of `python -m scripts.trace_demo` with the locally configured `LANGSMITH_API_KEY` (`lsv2_...`) and `LANGSMITH_TRACING=true`. Both `https://api.smith.langchain.com` and `https://eu.api.smith.langchain.com` returned **`HTTP 403 Forbidden`** on ingest and read endpoints. No trace URLs were fabricated. Fix the key permissions/validity (or workspace ID) in LangSmith and re-run `python -m scripts.trace_demo`.
- **Live LLM extraction & RAG generation**: Attempted real `gpt-4o-mini` calls with the locally configured `OPENAI_API_KEY` (`REPAIRFLOW_LLM=llm`). OpenAI returned **`HTTP 429 credit_balance_exhausted`** (*"You have no credits remaining"*). Crucially, the fallback path worked end-to-end live: all 4 extraction tests returned exact validated JSON via `rules_fallback:OpenAIRateLimitError`, and RAG returned `FAQ-01` via `verbatim_fallback:OpenAIRateLimitError` while escalating `"How much will the repair cost?"` with `handoff=true`.

## Full Suite Re-run

- `REPAIRFLOW_TEST_LIVE_PG=1 REPAIRFLOW_LLM=rules LANGSMITH_TRACING=false python -m pytest tests -q`: **37 passed in 10.59s** (`docs/pytest-results.txt`).
