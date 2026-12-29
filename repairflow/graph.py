"""LangGraph state machine: calling -> details -> decision -> optional human handoff."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, TypedDict
from zoneinfo import ZoneInfo

from langgraph.graph import END, START, StateGraph
from langsmith import traceable

from .extraction import Extractor
from .models import CallRequest, Details
from .rag import FAQ
from .scheduler import decide, find_customer, find_visit
from .storage import schedule

MENU = "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
ASK = "Please provide the appliance problem, address landmark and preferred time slot (or say keep my booked slot)."
NO_ANSWER = {"", "<no_answer>", "no answer", "[no answer]"}
KEYS = {"1": "confirm", "2": "cancel", "3": "reschedule"}
HANDOFF_STATUSES = {"urgent_handoff", "human_handoff", "clarification", "opt_out"}


class State(TypedDict, total=False):
    data: dict[str, Any]
    visit_id: str
    request_id: str
    input_responses: list[str]
    inject_failure: bool
    stage: str
    action: str
    remaining: list[str]
    details: dict[str, Any]
    transcript: list[dict[str, str]]
    responses: list[dict[str, Any]]
    logs: list[dict[str, str]]
    rag: list[dict[str, Any]]
    result: dict[str, Any]
    handoff: bool
    extraction_modes: list[str]


def say(state: State, text: str) -> None:
    state["transcript"].append({"role": "agent", "text": text})


def hear(state: State, text: str, kind: str) -> None:
    state["transcript"].append({"role": "customer", "text": text or "[no answer]"})
    state["responses"].append(
        {"sequence": len(state["responses"]) + 1, "response": text, "response_type": kind}
    )


def log(state: State, node: str, reason: str) -> None:
    state["logs"].append({"node": node, "reason": reason})


class RepairFlow:
    def __init__(self, store: Any, extractor: Extractor | None = None) -> None:
        self.store = store
        self.extractor = extractor or Extractor()
        self.faq = FAQ(self.extractor.mode)
        workflow = StateGraph(State)
        workflow.add_node("calling_agent", self.calling)
        workflow.add_node("detail_agent", self.detail)
        workflow.add_node("decision_agent", self.decision)
        workflow.add_node("human_handoff", self.human)
        workflow.add_edge(START, "calling_agent")
        workflow.add_conditional_edges(
            "calling_agent",
            lambda s: s["stage"],
            {"detail": "detail_agent", "decision": "decision_agent"},
        )
        workflow.add_edge("detail_agent", "decision_agent")
        workflow.add_conditional_edges(
            "decision_agent",
            lambda s: "human" if s["handoff"] else "end",
            {"human": "human_handoff", "end": END},
        )
        workflow.add_edge("human_handoff", END)
        self.graph = workflow.compile()

    def calling(self, state: State) -> State:
        visit = find_visit(state["data"], state["visit_id"])
        customer = find_customer(state["data"], visit["customer_id"])
        if customer["opt_out"] or visit["status"] == "cancelled":
            action = "blocked" if customer["opt_out"] else "closed"
            log(state, "calling_agent", f"No outbound contact: {action}.")
            return {**state, "stage": "decision", "action": action}

        say(state, MENU)
        replies = state["input_responses"] or [""]
        action = "invalid"
        for i, raw in enumerate(replies):
            value = raw.strip().lower()
            if value in NO_ANSWER:
                hear(state, raw, "no_answer")
                action = "no_answer"
                say(state, "No response recorded. We will try again before the visit.")
            elif value in KEYS:
                action = KEYS[value]
                hear(state, raw, "dtmf")
                prompts = {
                    "confirm": "Thank you. Let's confirm your details.",
                    "cancel": "I have recorded your cancellation request.",
                    "reschedule": "Of course. Let's find another available window.",
                }
                say(state, prompts[action])
                if action != "cancel":
                    say(state, ASK)
                log(state, "calling_agent", f"Received valid DTMF key {value}; action={action}.")
                remaining = replies[i + 1:]
                next_stage = "detail" if action != "cancel" or remaining else "decision"
                return {**state, "stage": next_stage, "action": action, "remaining": remaining}
            elif value.isdigit():
                hear(state, raw, "invalid_key")
                action = "invalid"
                say(state, "Invalid key. Please press 1, 2 or 3.")
            else:
                log(state, "calling_agent", "Routing free-text menu response to detail extraction.")
                return {**state, "stage": "detail", "action": "unknown", "remaining": replies[i:]}

        log(state, "calling_agent", action)
        return {**state, "stage": "decision", "action": action}

    def detail(self, state: State) -> State:
        aggregate = Details()
        action = state["action"]
        unknown_question = False
        seen_languages: set[str] = set()

        for raw in state.get("remaining", []):
            raw = raw.strip()
            if aggregate.opt_out:
                hear(state, raw, "ignored_after_opt_out")
                continue
            if raw.lower() in NO_ANSWER:
                hear(state, raw, "no_answer")
                continue
            if raw in KEYS:
                hear(state, raw, "dtmf")
                action = KEYS[raw]
                if aggregate.intent == "unavailable" and action == "reschedule":
                    aggregate.intent = "reschedule"
                continue
            if raw.isdigit():
                hear(state, raw, "invalid_key")
                say(state, "Invalid key. Please use 1, 2 or 3, or describe your request.")
                continue

            hear(state, raw, "free_text")
            current, mode = self.extractor.extract(raw)
            state["extraction_modes"].append(mode)
            seen_languages.add(current.language)

            for field in ("appliance_problem", "landmark", "question"):
                value = getattr(current, field)
                if value:
                    setattr(aggregate, field, value)

            if current.preferred_slot:
                aggregate.preferred_slot = current.preferred_slot
                aggregate.vague_time = False
            elif current.vague_time:
                aggregate.vague_time = True
                aggregate.preferred_slot = None

            aggregate.urgent |= current.urgent
            aggregate.opt_out |= current.opt_out

            if current.intent in ("confirm", "reschedule", "cancel", "unavailable"):
                aggregate.intent = current.intent
                action = current.intent if current.intent != "unavailable" else "reschedule"
            elif current.intent in ("urgent", "opt_out", "question") and aggregate.intent == "unknown":
                aggregate.intent = current.intent

            # Urgent hazards and opt-out requests always outrank FAQ lookups.
            if aggregate.urgent or aggregate.opt_out:
                continue
            if current.question:
                rag_result = self.faq.answer(current.question)
                state["rag"].append(rag_result)
                say(state, rag_result["answer"])
                unknown_question |= rag_result["handoff"]

        if seen_languages:
            if "mixed" in seen_languages or len(seen_languages) > 1:
                aggregate.language = "mixed"
            else:
                aggregate.language = next(iter(seen_languages))

        if unknown_question and not aggregate.urgent and not aggregate.opt_out:
            action = "unknown_question"
        elif state["rag"] and action == "unknown":
            action = "known_question"
        if aggregate.intent == "unknown" and action in ("confirm", "reschedule", "cancel"):
            aggregate.intent = action
        if action in ("confirm", "reschedule"):
            aggregate.clarification_needed = [
                field for field in ("appliance_problem", "landmark") if not getattr(aggregate, field)
            ]
            if aggregate.vague_time or (action == "reschedule" and not aggregate.preferred_slot):
                aggregate.clarification_needed.append("preferred_slot")

        modes_summary = ",".join(state["extraction_modes"]) or "none"
        log(state, "detail_agent", f"Extracted and validated reply(s); intent={aggregate.intent}; modes={modes_summary}.")
        return {**state, "action": action, "details": aggregate.model_dump()}

    def decision(self, state: State) -> State:
        if state.get("inject_failure"):
            raise RuntimeError(
                "Intentional synthetic failure before scheduling; trace/rollback demonstration."
            )
        details = Details.model_validate(state.get("details", {}))
        result = decide(state["data"], state["visit_id"], state["action"], details, details.preferred_slot)
        status = result["status"]
        handoff = status in HANDOFF_STATUSES
        visit = find_visit(state["data"], state["visit_id"])

        if status == "clarification":
            missing = ", ".join(details.clarification_needed) or "replacement visit details"
            say(
                state,
                f"Please clarify: can you confirm the visit, cancel it, or choose a specific available window? Missing details: {missing}.",
            )
        elif status == "slot_full":
            alts = ", ".join(result["alternatives"]) or "none"
            say(
                state,
                f"That window is full. Available windows: {alts}. Your existing booking is retained; please select another window.",
            )
        elif status == "urgent_handoff":
            say(
                state,
                "This could be unsafe. Stop using the appliance. If safe, disconnect power; if there is smoke or fire, leave the area and contact emergency services. A human coordinator will follow up.",
            )
        elif status == "opt_out":
            say(state, "Understood. You will not receive further automated calls.")
        elif status in ("blocked", "closed"):
            pass  # Internal log only; no outgoing customer contact.
        elif status == "awaiting_choice":
            say(state, MENU)
        elif status == "cancelled":
            say(state, "Your visit is cancelled.")
        elif status == "confirmed":
            say(state, f"Thank you. Your visit is confirmed for {visit['slot']} ({visit['technician_id']}).")
        elif status == "rescheduled":
            say(state, f"Your visit is rescheduled to {visit['slot']} ({visit['technician_id']}).")
        elif status == "human_handoff":
            say(state, "A human coordinator will review your request.")
        elif status == "retry":
            now = datetime.now(ZoneInfo("Asia/Kolkata"))
            start = datetime.fromisoformat(f"{visit['service_date']}T{visit['slot'][:5]}").replace(
                tzinfo=now.tzinfo
            )
            retry = min(now + timedelta(hours=2), start - timedelta(minutes=30))
            result["retry_at"] = retry.isoformat() if retry > now else None
            result["retry_policy"] = (
                "Suggested one retry before visit; dispatcher must enforce attempt limit and consent."
            )

        log(state, "decision_agent", result["reason"])
        return {**state, "result": result, "handoff": handoff, "details": details.model_dump()}

    def human(self, state: State) -> State:
        log(
            state,
            "human_handoff",
            "Queue for a human coordinator; original reservation retained unless explicitly cancelled.",
        )
        return {**state, "handoff": True}

    @traceable(name="RepairFlow confirmation run", run_type="chain")
    def run(self, request: CallRequest) -> dict[str, Any]:
        # Trace the full graph run even when invoked from the CLI or tests.
        def callback(data: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
            state = self.graph.invoke({
                "data": data,
                "visit_id": request.visit_id,
                "request_id": request.request_id,
                "input_responses": request.responses,
                "inject_failure": request.inject_failure,
                "stage": "",
                "action": "unknown",
                "remaining": [],
                "details": {},
                "transcript": [],
                "responses": [],
                "logs": [],
                "rag": [],
                "result": {},
                "handoff": False,
                "extraction_modes": [],
            })
            data.update(state["data"])
            result = {
                **state["result"],
                "handoff": state["handoff"],
                "details": state["details"],
                "request_id": request.request_id,
                "visit_id": request.visit_id,
                "transcript": state["transcript"],
                "responses": state["responses"],
                "logs": state["logs"],
                "rag": state["rag"],
                "extraction_modes": state["extraction_modes"],
                "schedule": schedule(data),
            }
            doc = {
                "_id": request.request_id,
                "visit_id": request.visit_id,
                "created_at": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),
                "transcript": result["transcript"],
                "responses": result["responses"],
                "extracted_json": result["details"],
                "decision_logs": result["logs"],
                "rag": result["rag"],
                "handoff": result["handoff"],
                "decision": {"status": result["status"], "reason": result["reason"]},
            }
            return result, doc

        return self.store.execute(request.model_dump(), callback)
