# Required Test Results

Executed with real LangGraph on independent fresh mock fixtures (`python -m repairflow.cli --all`).

| Case | Expected | Actual | Handoff | Result | Reason |
| --- | --- | --- | --- | --- | --- |
| 1 · Wrong key | `invalid_retry` | `invalid_retry` | False | PASS | Invalid DTMF; preserve slot and request 1, 2 or 3. |
| 2 · No answer | `retry` | `retry` | False | PASS | No answer; preserve reservation and retry once before the visit. |
| 3 · Confirmation withdrawn | `clarification` | `clarification` | True | PASS | Confirmation withdrawn; original slot held pending a precise replacement or cancellation. |
| 4 · Vague timing | `clarification` | `clarification` | True | PASS | Vague time; ask for one exact service window before changing schedule. |
| 5 · Full slot | `slot_full` | `slot_full` | False | PASS | Requested window is full; offer available alternatives without changing reservation. |
| 6 · Burning smell | `urgent_handoff` | `urgent_handoff` | True | PASS | Potential appliance hazard; coordinator must intervene. |
| 7 · Unknown repair cost | `human_handoff` | `human_handoff` | True | PASS | FAQ has no verified answer; coordinator must follow up. |
| 8 · Do not call | `opt_out` | `opt_out` | True | PASS | Customer revoked consent; future automated calls blocked; booking retained for manual follow-up. |

**8/8 required cases passed.**

Full automated suite (including all 3 live PostgreSQL 16 + MongoDB 7 tests): **37 passed, 0 skipped** (`docs/pytest-results.txt`, `docs/postgres-test-results.txt`).
Live database outputs: `docs/live-sql-output.txt` and `docs/live-mongo-output.txt`.
