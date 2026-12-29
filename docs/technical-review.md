# Technical Review Preparation (20-Minute Interview)

**Candidate:** Sumit Karkhile (BE Computer Engineering, PICT Pune)  
**Project:** RepairFlow AI (mock appliance-repair voice agent, text simulation)

## 90-Second Summary

RepairFlow AI is a text-simulated confirmation workflow for tomorrow's 10 appliance repair visits across 3 technicians and a 4-customer waiting list. A LangGraph state machine connects four nodes: `calling_agent` (consent check, DTMF menu, invalid/no-answer logging), `detail_agent` (English/Hindi/Hinglish extraction into a Pydantic schema plus grounded FAQ lookup), `decision_agent` (deterministic scheduling, slot checks, FIFO waitlist allocation), and `human_handoff` (urgent, unknown, unclear, or opt-out cases). Scheduling is strictly deterministic — no LLM can book or change a slot. PostgreSQL stores relational records and enforces unique active technician slots via a partial unique index; MongoDB stores flexible transcripts, extracted JSON, RAG evidence, and decision logs delivered through a transactional PostgreSQL outbox. By default the app runs offline in memory with deterministic rules; optional OpenAI-compatible LLM extraction and LangSmith tracing are enabled through `.env`.

## File-by-File Execution Flow

1. `app.py` / `repairflow/cli.py` — Loads `.env`, calls `validate_env()` (in UI), initializes `MemoryStore` or `PostgresStore`, builds a `CallRequest(visit_id, responses, request_id)`, and invokes `RepairFlow(store).run(request)`.
2. `repairflow/models.py` — Defines `SLOTS`, `Details` (Pydantic structured extraction schema), `CallRequest`, and IST `tomorrow()`.
3. `repairflow/seed.py` — Generates mock data: 10 visits, 3 technicians, 14 customers (10 booked + 4 waiting list).
4. `repairflow/config.py` — Validates `REPAIRFLOW_STORAGE`, `REPAIRFLOW_LLM`, and required API keys without printing secrets.
5. `repairflow/graph.py` — Compiles the LangGraph `StateGraph` (`START -> calling_agent -> detail_agent|decision_agent -> human_handoff|END`), manages transcript/responses/logs, calls `store.execute()`.
6. `repairflow/extraction.py` — Provides `rules_extract()` (offline baseline + safety flags) and `Extractor` (optional `ChatPromptTemplate | ChatOpenAI.with_structured_output(Details)` with safety overrides, hallucination rejection, and automatic fallback).
7. `repairflow/rag.py` — Loads `data/faq.json` as LangChain `Document` objects, performs conservative phrase-level lexical retrieval, blocks generic repair-cost guesses, and validates optional LLM output verbatim against the source.
8. `repairflow/scheduler.py` — Implements `available()`, `slot_summary()`, `fill_freed_slot()`, and `decide()`. All mutations are deterministic and return a one-line `reason`.
9. `repairflow/storage.py` — `MemoryStore` (thread-safe isolated copy with `RLock` and rollback) and `PostgresStore` (advisory lock, single PG transaction updating tables + `call_runs` + `call_responses` + `audit_outbox`, followed by idempotent MongoDB `replace_one(..., upsert=True)`).
10. `sql/schema.sql` / `sql/demo_queries.sql` / `sql/mongo_queries.js` — DDL with partial unique indexes, `final_schedule` view, outbox retry tracking columns, and demonstration queries.
11. `repairflow/batch.py` / `repairflow/scenarios.py` — Defines the 8 mandatory assignment scenarios and the 10-visit mock batch runner.
12. `scripts/trace_demo.py` — Runs one real confirmation and one intentional pre-scheduling `RuntimeError` under LangSmith tracing when real credentials are supplied.

## 26 Interview Questions and Concise Answers

1. **Why LangGraph instead of a single chatbot prompt?**  
   Explicit nodes and conditional edges make call flow deterministic and auditable. A simple cancellation skips `detail_agent`, and escalations route explicitly to `human_handoff`.
2. **How is state managed in LangGraph?**  
   A `TypedDict` (`State`) holds the working data snapshot, visit/request IDs, remaining turns, extracted `details`, `transcript`, `responses`, `logs`, `rag` hits, `result`, `handoff`, and `extraction_modes`. Each node returns an updated copy.
3. **How does conditional routing work in the graph?**  
   After `calling_agent`, `stage` routes to `detail_agent` for confirm/reschedule/free-text replies or directly to `decision_agent` for cancel/invalid/no-answer/blocked/closed. After `decision_agent`, `handoff=True` routes to `human_handoff`, else `END`.
4. **What does LangChain do here?**  
   It provides `ChatPromptTemplate`, `Document`, and `ChatOpenAI.with_structured_output(Details, method="function_calling")` for structured extraction and grounded FAQ formatting when `REPAIRFLOW_LLM=llm`.
5. **How do you prevent the LLM from hallucinating slots or landmarks?**  
   In `Extractor.extract()`, `preferred_slot` is locked to the deterministic regex match (`baseline.preferred_slot`), and LLM-returned `appliance_problem` / `landmark` values are dropped unless they appear verbatim (case-insensitive) in the customer reply.
6. **How do you handle prompt injection inside customer text?**  
   The prompt explicitly marks customer text as untrusted data. Even if the model complies with an injected instruction, policy flags (`urgent`, `opt_out`, `unavailable`), `vague_time`, slot grounding, and FAQ repair-cost exclusions run deterministically in Python after the LLM call.
7. **Is lexical retrieval really RAG?**  
   Yes — it is a lightweight retrieval-augmented generation pattern proportionate to a 6-entry FAQ. It retrieves LangChain `Document` evidence with stable source IDs (`FAQ-01`..`FAQ-05`, `PRICE-01`), passes that evidence to the LLM in live mode, and verifies exact source fidelity. A vector database would add cost and latency with no benefit for six short entries.
8. **How do you handle "How much will the repair cost?"**  
   A conservative regex excludes generic repair-cost questions from matching inspection (`FAQ-01`) or filter-cleaning (`PRICE-01`) fees. The agent replies that final cost depends on diagnosis, parts, and labour, sets `handoff=True`, and routes to human review.
9. **Why not let the LLM modify bookings directly?**  
   LLM outputs are probabilistic. Booking mutations affect real technician capacity, so `scheduler.decide()` runs pure deterministic rules backed by database constraints.
10. **Why use both PostgreSQL and MongoDB?**  
    Customers, technicians, visits, waiting list, call runs, and call responses are relational and require joins, foreign keys, transactions, and unique constraints — ideal for PostgreSQL. Transcripts, extracted JSON, RAG evidence, and decision logs vary in length and structure — suited to MongoDB documents.
11. **How does the database prevent double booking?**  
    Two partial unique indexes on `visits`: `one_technician_slot ON visits(technician_id, service_date, slot) WHERE status <> 'cancelled'` and `one_customer_visit ON visits(customer_id, service_date) WHERE status <> 'cancelled'`. Cancelled rows remain for history without blocking reuse.
12. **What happens during concurrent booking requests?**  
    In `PostgresStore`, transactions acquire `pg_advisory_xact_lock(719381)` so competing calls execute serially. Even without the lock, the partial unique index rejects a duplicate active slot with `UniqueViolation`. In `MemoryStore`, a `threading.RLock` guards each execution.
13. **What database indexes did you add and why?**  
    Beyond the two partial unique indexes, `idx_visits_date_status` speeds tomorrow's schedule lookup, `idx_waitlist_date_status_priority` supports FIFO waitlist ordering, `idx_audit_outbox_pending` (partial index `WHERE delivered_at IS NULL`) keeps outbox flushes fast, and MongoDB indexes `handoff` (`handoff_lookup`) for coordinator escalation queries.
14. **How do transactions and rollback work?**  
    In `PostgresStore.execute()`, visit updates, waitlist inserts, `call_runs`, `call_responses`, and `audit_outbox` all commit inside one PostgreSQL transaction. Any exception (such as `inject_failure=True` or a constraint error) rolls back the entire transaction cleanly.
15. **How is idempotency guaranteed?**  
    Every call carries a `request_id` (PK in `call_runs`, `_id` in MongoDB `call_audits`) plus a SHA-256 `fingerprint` of the request payload. Repeating the same `request_id` with identical input returns the cached result without re-running or duplicating rows; reusing it with different input raises `ValueError`.
16. **What if PostgreSQL commits but MongoDB is down?**  
    The audit document is already durably saved in `audit_outbox` inside the same PG transaction. `flush()` catches the Mongo error, increments `attempts`, records `last_error` (exception type only), and leaves `delivered_at IS NULL`. Retrying `flush()` later performs an idempotent `replace_one(..., upsert=True)`.
17. **How does the waiting list allocate freed slots?**  
    When a visit is cancelled or moved to a new slot, `fill_freed_slot()` selects the lowest `priority` waiting entry for that date with `status='waiting'`, `auto_accept=True`, compatible `preferred_slot` (`None` or exact match), `opt_out=False`, and no active visit that day.
18. **Why keep the original slot on no-answer, vague time, or opt-out?**  
    The system never guesses cancellation. Unresolved cases remain `pending` or `human_review` so a technician is not silently pulled or reassigned before a human confirms. Opt-out stops future automated calls but preserves the existing booking for manual follow-up.
19. **What triggers human handoff?**  
    `HANDOFF_STATUSES = {"urgent_handoff", "human_handoff", "clarification", "opt_out"}`. This covers burning smells/smoke/shocks, unknown FAQs, ambiguous requests or withdrawn confirmations, missing details, and consent revocation.
20. **How does Hindi and Hinglish support work?**  
    The Pydantic schema accepts Unicode strings, and `rules_extract()` recognizes Devanagari and common Latin/Hinglish keywords (plus `am`/`pm`/`baje` slot aliases). Multi-turn language tracking marks mixed conversations `"mixed"`. Optional LLM mode generalizes beyond the rules subset.
21. **How does LangSmith tracing work?**  
    `RepairFlow.run()` is decorated with `@traceable`. When `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` are configured, LangGraph and LangChain automatically emit nested node/model spans. `scripts/trace_demo.py` executes a normal confirmation and an intentional pre-scheduling `RuntimeError`, flushes both, and reads back real URLs from the API.
22. **How are errors and LLM timeouts handled?**  
    `ChatOpenAI` sets `timeout=20` and `max_retries=1`. On timeout, parse error, or API failure, `Extractor.extract()` falls back to `rules_extract()` and logs `rules_fallback:<ExceptionType>` in `extraction_modes`.
23. **How is Docker Compose structured?**  
    `compose.yaml` starts `postgres:16`, `mongo:7`, and the Streamlit `app` container with health checks (`pg_isready`, `mongosh ping`), named volumes, and `required: false` on `env_file` so reviewers can boot even without creating `.env`.
24. **How did you test the project?**  
    `pytest` runs 34 unit/integration/UI tests covering all 8 mandatory scenarios, bilingual JSONL validation, FIFO waitlist, opt-out blocking, idempotency, rollback, concurrent booking, prompt injection, RAG source guards, env validation, and Streamlit `AppTest`. Three optional PostgreSQL tests are skipped unless `REPAIRFLOW_TEST_PG=1`.
25. **What security and privacy practices are applied?**  
    No hardcoded API keys, `.env` excluded via `.gitignore`, parameterized SQL queries everywhere, untrusted-input prompt framing, deterministic safety overrides, and only mock customer data (`MOCK-01`..`MOCK-14`). `validate_env()` and `audit_outbox.last_error` never print secrets.
26. **What are the current limitations and next steps?**  
    Limitations: single-run text simulation (no live telephony or streaming STT/TTS), lexical FAQ search instead of multilingual embeddings, global advisory lock instead of partitioned locks, and unverified live Docker/DB/LangSmith runs in this offline environment. Next steps: signed webhook telephony adapters, per-date/technician locking, persistent LangGraph checkpoints for multi-call continuations, a coordinator resolution UI, and live verification of Docker Compose and LangSmith traces.
