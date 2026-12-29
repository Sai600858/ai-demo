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

- **Live Gemini LLM verification (`gemini-3.5-flash-lite` via Google's OpenAI-compatible endpoint)** — saved in `docs/live-gemini-verification.json`:
  - **5/5 bilingual extractions** returned `mode: "llm"` (no fallback): English confirm, Hindi reschedule (`पानी लीक`, `मंदिर`, `16:00-18:00`), urgent burning smell, vague timing, and Hinglish (`no power`, `स्कूल`, `11:00-13:00`, `language: "mixed"`).
  - **Grounded RAG**: fixed `RAG_PROMPT` in `repairflow/rag.py` to request the *complete retrieved evidence text verbatim, including all sentences* (Gemini previously truncated `FAQ-01` to its first sentence). After the fix, both `FAQ-01` (`INR 299`) and `PRICE-01` (`INR 399`) returned `generation_mode: "llm_grounded"`, while `"How much will the repair cost?"` escalated with `handoff: true`, `source_ids: []`, and `generation_mode: "no_evidence"`.
  - **8/8 mandatory scenarios** passed end-to-end through LangGraph using live Gemini (`extraction_modes: ["llm"]` on all 6 free-text scenarios).
  - **Hindi reschedule (`V03`)** passed live with `status: "rescheduled"`, `waitlist_filled: "WL-W01"`, `extraction_modes: ["llm"]`.

- **Real LangSmith traces (AWS US endpoint `https://aws.api.smith.langchain.com`)** — saved in `docs/langsmith-traces.json`:
  - Root cause of earlier `403`: the account belongs to the **AWS US region**, not default GCP US (`api.smith.langchain.com`). After setting `LANGSMITH_ENDPOINT=https://aws.api.smith.langchain.com` in `.env`, `/workspaces` and `/sessions` returned `200 OK` (`Workspace 1`).
  - **Successful trace** (`run_id=53b83bbc-a800-449b-905a-1da3173a94f7`, `status=success`, 12 nested spans incl. `calling_agent`, `detail_agent`, `ChatPromptTemplate`, `ChatOpenAI`, `PydanticToolsParser`, `decision_agent`):
    - Share URL: https://aws.smith.langchain.com/public/185adaca-94fd-4c31-9705-e421a5c1f641/r
  - **Failed trace** (`run_id=3287b809-fc7e-4337-90c4-0dcf9aa0d348`, `status=error`, 11 nested spans; `decision_agent` raises intentional `RuntimeError` before scheduling):
    - Share URL: https://aws.smith.langchain.com/public/7275c28b-8a94-4e64-b01e-7bec8e9c9b9f/r

## Full Suite Re-run

- `REPAIRFLOW_TEST_LIVE_PG=1 REPAIRFLOW_LLM=rules LANGSMITH_TRACING=false python -m pytest tests -q`: **37 passed** (`docs/pytest-results.txt`).
