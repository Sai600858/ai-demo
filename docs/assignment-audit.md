# Shramii Assignment Compliance Audit

Requirement-by-requirement audit against the original assignment PDF (AI/ML Intern Assignment: Voice AI Agent).

| Assignment Requirement | Implementation File(s) | Status | Verification Evidence |
| --- | --- | --- | --- |
| Scenario: 10 visits, 3 technicians, 4 waiting list (mock data only) | `repairflow/seed.py` | Complete | Live PG `final_schedule` & `waiting_list` (`docs/live-sql-output.txt`) |
| Task 1: Calling agent menu (`1` confirm, `2` cancel, `3` reschedule), save invalid/no-answer | `repairflow/graph.py`, `sql/schema.sql` | Complete | 17 live `call_responses` rows incl. `invalid_key` & `no_answer` |
| Task 2: Detail agent — problem, landmark, slot; Hindi/English -> structured JSON | `repairflow/extraction.py`, `repairflow/models.py` | Complete — verified live with Gemini `gemini-3.5-flash-lite` (`mode: "llm"`) | `docs/live-gemini-verification.json`, `test_training_data`, live Hindi row in PG |
| Task 3: Decision agent — schedule, waitlist allocation, human handoff, one-line reason | `repairflow/scheduler.py` | Complete | `WL-W01` & `WL-W03` allocated in live PG; all decisions carry `reason` |
| Task 4: One-page integration design (APIs, webhooks, DB tables, failure handling) | `docs/integration-design.pdf`, `docs/integration-design.md` | Complete | Rendered one-page PDF included |
| Tool: LangGraph state, conditional routing, human handoff | `repairflow/graph.py` | Complete | Compiled `StateGraph` executed in tests & live Docker app |
| Tool: LangChain model calls, prompts, structured output | `repairflow/extraction.py`, `repairflow/rag.py` | Complete — verified live with Gemini `gemini-3.5-flash-lite` (`llm` & `llm_grounded`) | `docs/live-gemini-verification.json`, `test_rag_generated_answer_guard` |
| Tool: RAG over short FAQ & price list; escalate if missing | `repairflow/rag.py`, `data/faq.json` | Complete — `FAQ-01` & `PRICE-01` verified live as `llm_grounded`; repair cost escalated | `docs/live-gemini-verification.json`, `test_all_faq_sources` |
| Tool: LangSmith — 1 successful & 1 failed trace | `scripts/trace_demo.py`, `docs/langsmith-traces.json` | Complete — both real traces uploaded & publicly shared on AWS US | Success & error URLs verified (`status=success` / `status=error`) |
| DB: PostgreSQL schema + tomorrow's schedule query + prevent double booking | `sql/schema.sql`, `sql/demo_queries.sql`, `repairflow/storage.py` | Complete | Verified live against Docker `postgres:16` (`docs/live-sql-output.txt`, `docs/postgres-test-results.txt`) |
| DB: MongoDB saved doc + query for human handoffs | `repairflow/storage.py`, `sql/mongo_queries.js` | Complete | Verified live against Docker `mongo:7` (`docs/live-mongo-output.txt`) |
| README explains why each DB is used & double-booking guard | `README.md` | Complete | Section 10 |
| All 8 mandatory test cases | `repairflow/scenarios.py`, `tests/test_flow.py` | Complete | 8/8 passed (`docs/test-results.md`, `docs/test-results.jsonl`) |
| 10 bilingual JSONL examples | `data/training.jsonl` | Complete | Validated against `Details` schema in `test_training_data` |
| Flow diagram | `docs/architecture.pdf`, `docs/architecture.png` | Complete | Matches final 4-node graph + PG/Mongo outbox |
| 3-minute demo video | `docs/demo-script.md` (manual live recording pending) | Pending manual step | Offline captioned walkthrough exists; live recording needs user + LangSmith links |
| Code repository ready for GitHub | `.gitignore`, `requirements.txt`, `compose.yaml` | Committed locally on `main` (awaiting remote URL & approval to push) | `.env`, `.venv/`, caches verified excluded |
