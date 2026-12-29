# 3-Minute Demo Recording Script - Sumit Karkhile

**Before recording:** start Docker Compose (`docker compose up --build -d`) so PostgreSQL and MongoDB are live, add your real `LANGSMITH_API_KEY` and `LANGSMITH_TRACING=true` to `.env`, run `python -m scripts.trace_demo`, and open both real trace URLs. Never show API keys on screen.

| Time | Screen / Action | Narration Outline |
| --- | --- | --- |
| 0:00-0:20 | Title, `docs/architecture.png`, and dashboard overview (6 metrics) | Introduce RepairFlow AI: text-simulated Voice AI Agent confirming tomorrow's 10 visits across 3 technicians and 4 waiting-list customers. |
| 0:20-0:45 | Select `V01`, run `Successful confirmation (EN)`. Expand transcript and extracted JSON. | Walk through LangGraph (`calling_agent` -> `detail_agent` -> `decision_agent`), Pydantic extraction, and note whether rules or live LLM mode is active. |
| 0:45-1:10 | Select another visit, run `Hindi reschedule (HI)`. Open `Technician schedule` tab to show open slots & waiting list. | Show Hindi/English extraction, deterministic availability check, slot release, and FIFO waiting-list assignment. |
| 1:10-1:30 | Open `Test results` tab, click `Execute test suite`; highlight burning smell and unknown repair cost. | Confirm all 8 required scenarios pass, urgent safety escalation, diagnosis-dependent cost fallback, full-slot alternatives, and opt-out blocking. |
| 1:30-1:55 | Terminal: `docker compose exec postgres psql -U repairflow -d repairflow` and run `sql/demo_queries.sql` (`final_schedule`, open slots). | Explain relational tables, partial unique index preventing double booking, transactional outbox, and `attempts`/`last_error` tracking. |
| 1:55-2:15 | Terminal: `docker compose exec mongo mongosh repairflow` and run `sql/mongo_queries.js`. | Show one saved call document and the `{ handoff: true }` query for coordinator review; explain idempotent `_id = request_id`. |
| 2:15-2:35 | Browser: open real successful and failed LangSmith trace URLs. | Show nested graph nodes on the successful run and the intentional pre-scheduling failure rollback trace. |
| 2:35-2:50 | Show `docs/integration-design.pdf`, `data/training.jsonl`, and `docs/pytest-results.txt`. | Summarize signed webhooks, idempotent APIs, retryable outbox, 10 bilingual JSONL samples, and test results. |
| 2:50-3:00 | Show GitHub repository `README.md` and close. | Wrap up with setup reproducibility and invite questions for the 20-minute review. |

Always state honestly which mode (`rules` vs `llm`) is active and whether any external service is unavailable.
