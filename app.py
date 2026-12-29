import os
import uuid

import streamlit as st
from dotenv import load_dotenv

from repairflow.batch import run_batch
from repairflow.config import validate_env
from repairflow.extraction import Extractor
from repairflow.graph import RepairFlow
from repairflow.models import CallRequest
from repairflow.scenarios import SCENARIOS
from repairflow.scheduler import slot_summary
from repairflow.storage import MemoryStore, get_store, schedule

load_dotenv()

st.set_page_config(
    page_title="RepairFlow AI - Dispatch Console",
    layout="wide",
)

st.markdown(
    """<style>
.block-container { max-width: 1240px; padding-top: 1.75rem; }
[data-testid="stMetric"] {
    border: 1px solid rgba(128, 128, 128, 0.22);
    border-radius: 6px;
    padding: 12px 14px;
}
[data-testid="stSidebar"] { border-right: 1px solid rgba(128, 128, 128, 0.16); }
</style>""",
    unsafe_allow_html=True,
)

if "store" not in st.session_state:
    try:
        validate_env()
        st.session_state.store = get_store()
    except Exception as exc:
        st.error(f"Configuration or storage error: {type(exc).__name__}: {exc}")
        st.stop()

store = st.session_state.store
data = store.snapshot()
service_date = data["visits"][0]["service_date"]
active_schedule = schedule(data, include_cancelled=False)
open_slots = slot_summary(data, service_date)
mode_label = "In-memory (isolated session)" if isinstance(store, MemoryStore) else "PostgreSQL + MongoDB"

st.sidebar.title("RepairFlow AI")
st.sidebar.caption("Dispatch console (mock data only)")
st.sidebar.info(
    f"Storage: {mode_label}\n\n"
    f"Service date: {service_date} (IST)\n\n"
    f"Extraction: {os.getenv('REPAIRFLOW_LLM', 'rules')}"
)

if isinstance(store, MemoryStore):
    if st.sidebar.button("Reset mock workspace", use_container_width=True):
        st.session_state.store = MemoryStore()
        st.session_state.pop("result", None)
        st.session_state.pop("batch_results", None)
        st.rerun()
else:
    pending_outbox = store.pending_outbox_count()
    st.sidebar.caption(f"Pending audit outbox: {pending_outbox}")
    if st.sidebar.button("Retry pending audit delivery", use_container_width=True):
        delivered = store.flush()
        st.sidebar.success(f"Delivered {delivered} document(s).")

st.title("Tomorrow's service operations")
st.caption("Confirm repair visits, collect customer details, and manage technician schedules.")

active_visits = len(active_schedule)
confirmed_visits = sum(v["status"] == "confirmed" for v in data["visits"])
pending_visits = sum(v["status"] in ("booked", "pending") for v in data["visits"])
review_visits = sum(v["status"] == "human_review" for v in data["visits"])
waiting_count = sum(w["status"] == "waiting" for w in data["waitlist"])

col1, col2, col3, col4, col5, col6 = st.columns(6)
col1.metric("Active visits", active_visits, help="Excludes cancelled visits. See Technician schedule to include cancelled history.")
col2.metric("Confirmed", confirmed_visits)
col3.metric("Pending", pending_visits, help="Visits in booked or pending status.")
col4.metric("Needs review", review_visits, help="Visits in human_review status (urgent, unknown FAQ, or opt-out).")
col5.metric("Open slots", len(open_slots))
col6.metric("Waitlist", waiting_count)

tab_sim, tab_sched, tab_audit, tab_tests = st.tabs([
    "Customer simulation",
    "Technician schedule",
    "Audit logs",
    "Test results",
])

with tab_sim:
    left, right = st.columns([0.9, 1.1])
    with left:
        st.subheader("Simulate a call")
        visit_labels = {
            v["id"]: f"{v['id']} | {v['appliance']} | {v['slot']} | {v['status']}"
            for v in data["visits"]
        }
        visit_id = st.selectbox("Booked visit", list(visit_labels), format_func=lambda k: visit_labels[k])

        examples: dict[str, str] = {
            "Custom (English)": "1\nProblem: not spinning; Landmark: City Mall; keep my booked slot",
            "Successful confirmation (EN)": "1\nProblem: not spinning; Landmark: City Mall; keep my booked slot",
            "Cancellation + waitlist (EN)": "2",
            "Hindi reschedule (HI)": "3\nसमस्या: चालू नहीं; लैंडमार्क: शिवाजी चौक; 16:00-18:00",
            "Hinglish mixed (EN/HI)": "1\nProblem: no power; लैंडमार्क: स्कूल; keep my booked slot",
            "Known FAQ - inspection fee (EN)": "1\nWhat is the inspection fee?\nProblem: not spinning; Landmark: City Mall; keep my booked slot",
        }
        for title, replies, _ in SCENARIOS:
            examples[title] = "\n".join(replies)

        preset = st.selectbox("Example scenario", list(examples))
        raw_replies = st.text_area(
            "Customer replies (one turn per line)",
            value=examples[preset],
            key=f"replies-{preset}",
            height=170,
            help="Use 1 (confirm), 2 (cancel), 3 (reschedule), <NO_ANSWER>, or free text in English/Hindi/Hinglish.",
        )

        if st.button("Run call", type="primary", use_container_width=True):
            with st.spinner("Running LangGraph workflow..."):
                try:
                    request = CallRequest(
                        visit_id=visit_id,
                        responses=raw_replies.splitlines(),
                        request_id=str(uuid.uuid4()),
                    )
                    st.session_state.result = RepairFlow(store).run(request)
                    st.rerun()
                except Exception as exc:
                    st.error(f"Execution failed: {type(exc).__name__}: {exc}")

    with right:
        st.subheader("Conversation & decision")
        result = st.session_state.get("result")
        if not result:
            st.info("Select a booked visit and scenario, then run the call.")
        else:
            for turn in result["transcript"]:
                with st.chat_message("assistant" if turn["role"] == "agent" else "user"):
                    st.write(turn["text"])
            if not result["transcript"]:
                st.caption("No outgoing call was placed (opted-out or closed visit).")

            st.markdown(f"**Decision:** `{result['status']}`")
            st.write(result["reason"])
            if result["handoff"]:
                st.warning("Escalation status: queued for human coordinator review.")
            else:
                st.caption("Escalation status: none required.")
            if result.get("alternatives"):
                st.write("Available alternative windows:", ", ".join(result["alternatives"]))
            if result.get("waitlist_filled"):
                st.success(f"Waitlist allocation: {result['waitlist_filled']}")
            if result.get("retry_at"):
                st.caption(f"Suggested retry time: {result['retry_at']}")

            with st.expander("Extracted structured JSON", expanded=True):
                st.json(result["details"])
            with st.expander("FAQ retrieval evidence & extraction mode"):
                st.json({"rag": result["rag"], "extraction_modes": result["extraction_modes"]})
            with st.expander("Agent decision logs"):
                st.json(result["logs"])

with tab_sched:
    st.subheader("Technician schedule")
    top_left, top_right = st.columns([0.5, 0.5])
    with top_left:
        show_cancelled = st.checkbox("Include cancelled visits", value=True)
    with top_right:
        if st.button("Simulate all ten original visits"):
            with st.spinner("Running batch simulation..."):
                st.session_state.batch_results = run_batch(store)
            st.rerun()

    if st.session_state.get("batch_results"):
        st.caption("Latest ten-visit batch results")
        st.dataframe(st.session_state.batch_results, hide_index=True, use_container_width=True)

    schedule_rows = schedule(data, include_cancelled=show_cancelled)
    st.dataframe(schedule_rows, hide_index=True, use_container_width=True)

    sched_left, sched_right = st.columns(2)
    with sched_left:
        st.subheader("Available time slots")
        if open_slots:
            st.dataframe(open_slots, hide_index=True, use_container_width=True)
        else:
            st.info("No open technician slots remain for tomorrow.")
    with sched_right:
        st.subheader("Waiting list status")
        st.dataframe(data["waitlist"], hide_index=True, use_container_width=True)

    st.caption("PostgreSQL schedule query (sql/demo_queries.sql)")
    st.code(
        "SELECT service_date, technician_id, technician, slot, visit_id, customer, appliance, status\n"
        "FROM final_schedule\n"
        "WHERE service_date = ((now() AT TIME ZONE 'Asia/Kolkata')::date + 1)\n"
        "ORDER BY technician_id, slot;",
        language="sql",
    )

with tab_audit:
    st.subheader("Call audit logs")
    try:
        docs = store.audit()
        handoff_count = sum(bool(d.get("handoff")) for d in docs)
        st.write(f"{len(docs)} saved document(s) | {handoff_count} flagged handoff=true (includes clarifications)")
        human_only = st.checkbox("Handoff cases only (handoff=true)", value=False)
        visible = [d for d in docs if not human_only or d.get("handoff")]

        if visible:
            summary_rows = [
                {
                    "request_id": d["_id"],
                    "visit_id": d["visit_id"],
                    "status": d["decision"]["status"],
                    "handoff": d["handoff"],
                    "reason": d["decision"]["reason"],
                }
                for d in visible
            ]
            st.dataframe(summary_rows, hide_index=True, use_container_width=True)
            selected_id = st.selectbox("Inspect full document", [d["_id"] for d in visible])
            st.json(next(d for d in visible if d["_id"] == selected_id))
        else:
            st.info("No matching audit documents yet.")
    except Exception as exc:
        st.warning(f"Audit store unavailable ({type(exc).__name__}); retry delivery once recovered.")

    st.caption("MongoDB human-handoff query (sql/mongo_queries.js)")
    st.code(
        "db.call_audits.find({ handoff: true }, { visit_id: 1, decision: 1, extracted_json: 1 })",
        language="javascript",
    )

with tab_tests:
    st.subheader("Eight required scenarios")
    st.caption("Each case runs on an isolated fresh mock fixture using deterministic rules extraction.")
    if st.button("Execute test suite"):
        rows = []
        for idx, (title, replies, expected) in enumerate(SCENARIOS, 1):
            req = CallRequest(responses=replies, request_id=f"ui-test-{idx}")
            res = RepairFlow(MemoryStore(), Extractor("rules")).run(req)
            rows.append({
                "Case": title,
                "Expected": expected,
                "Actual": res["status"],
                "Handoff": res["handoff"],
                "Pass": res["status"] == expected,
                "Reason": res["reason"],
            })
        st.session_state.test_output = rows

    if st.session_state.get("test_output"):
        rows = st.session_state.test_output
        passed = sum(row["Pass"] for row in rows)
        st.success(f"{passed}/{len(rows)} required scenarios passed.")
        st.dataframe(rows, hide_index=True, use_container_width=True)
