"""Deterministic schedule mutation; no LLM can book a slot."""
from __future__ import annotations

from typing import Any

from .models import Details, SLOTS


def find_visit(data: dict[str, Any], visit_id: str) -> dict[str, Any]:
    for visit in data["visits"]:
        if visit["id"] == visit_id:
            return visit
    raise ValueError(f"Unknown visit_id: {visit_id}")


def find_customer(data: dict[str, Any], customer_id: str) -> dict[str, Any]:
    for customer in data["customers"]:
        if customer["id"] == customer_id:
            return customer
    raise ValueError(f"Unknown customer_id: {customer_id}")


def available(
    data: dict[str, Any], date: str, exclude_id: str | None = None
) -> list[tuple[str, str]]:
    taken = {
        (v["technician_id"], v["slot"])
        for v in data["visits"]
        if v["service_date"] == date and v["status"] != "cancelled" and v["id"] != exclude_id
    }
    return [
        (tech["id"], slot)
        for slot in SLOTS
        for tech in data["technicians"]
        if (tech["id"], slot) not in taken
    ]


def slot_summary(data: dict[str, Any], date: str) -> list[dict[str, str]]:
    """Return currently open (technician, slot) windows for a given service date."""
    techs = {t["id"]: t["name"] for t in data["technicians"]}
    return [
        {"technician_id": tech_id, "technician": techs[tech_id], "slot": slot}
        for tech_id, slot in available(data, date)
    ]


def fill_freed_slot(data: dict[str, Any], date: str, tech: str, slot: str) -> str | None:
    if (tech, slot) not in available(data, date):
        return None
    for entry in sorted(data["waitlist"], key=lambda x: (x["priority"], x["id"])):
        if entry["status"] != "waiting" or entry["service_date"] != date or not entry["auto_accept"]:
            continue
        if entry["preferred_slot"] not in (None, slot):
            continue
        if find_customer(data, entry["customer_id"])["opt_out"]:
            continue
        has_active_visit = any(
            v["customer_id"] == entry["customer_id"]
            and v["service_date"] == date
            and v["status"] != "cancelled"
            for v in data["visits"]
        )
        if has_active_visit:
            continue
        visit_id = f"WL-{entry['id']}"
        # Preserve history if a former waitlist visit already existed and was cancelled.
        if any(v["id"] == visit_id for v in data["visits"]):
            continue
        data["visits"].append({
            "id": visit_id,
            "customer_id": entry["customer_id"],
            "technician_id": tech,
            "service_date": date,
            "slot": slot,
            "appliance": entry["appliance"],
            "status": "waitlist_booked",
            "problem": None,
            "landmark": None,
        })
        entry["status"] = "booked"
        return visit_id
    return None


def decide(
    data: dict[str, Any],
    visit_id: str,
    action: str,
    details: Details,
    requested_slot: str | None,
) -> dict[str, Any]:
    visit = find_visit(data, visit_id)
    date = visit["service_date"]
    old = (visit["technician_id"], visit["slot"])
    output: dict[str, Any] = {
        "status": "pending",
        "reason": "",
        "alternatives": [],
        "waitlist_filled": None,
    }

    def finish(status: str, reason: str, visit_status: str | None = None) -> dict[str, Any]:
        output.update(status=status, reason=reason)
        if visit_status:
            visit["status"] = visit_status
        return output

    if action == "blocked":
        return finish("blocked", "Customer has opted out; no call initiated.")
    if action == "closed":
        return finish("closed", "This visit is already cancelled; no call initiated.")
    if details.opt_out:
        find_customer(data, visit["customer_id"])["opt_out"] = True
        if details.urgent:
            return finish(
                "urgent_handoff",
                "Urgent hazard reported; future automated calls disabled.",
                "human_review",
            )
        return finish(
            "opt_out",
            "Customer revoked consent; future automated calls blocked; booking retained for manual follow-up.",
            "human_review",
        )
    if details.urgent:
        return finish(
            "urgent_handoff",
            "Potential appliance hazard; coordinator must intervene.",
            "human_review",
        )
    if action == "known_question":
        return finish(
            "awaiting_choice",
            "FAQ question answered; awaiting a confirmation, cancellation or reschedule choice.",
            "pending",
        )
    if action == "unknown_question":
        return finish(
            "human_handoff",
            "FAQ has no verified answer; coordinator must follow up.",
            "human_review",
        )
    if action == "no_answer":
        return finish(
            "retry",
            "No answer; preserve reservation and retry once before the visit.",
            "pending",
        )
    if action == "invalid":
        return finish(
            "invalid_retry",
            "Invalid DTMF; preserve slot and request 1, 2 or 3.",
            "pending",
        )
    if action == "cancel":
        visit["status"] = "cancelled"
        output["waitlist_filled"] = fill_freed_slot(data, date, *old)
        reason = (
            "Customer cancelled; freed slot assigned to first eligible pre-consenting waitlist customer."
            if output["waitlist_filled"]
            else "Customer cancelled; slot released with no eligible waitlist customer."
        )
        return finish("cancelled", reason)
    if details.intent == "unavailable":
        return finish(
            "clarification",
            "Confirmation withdrawn; original slot held pending a precise replacement or cancellation.",
            "pending",
        )
    if action not in ("confirm", "reschedule"):
        return finish(
            "human_handoff",
            "Customer intent is unclear; coordinator must review.",
            "human_review",
        )
    if details.vague_time:
        return finish(
            "clarification",
            "Vague time; ask for one exact service window before changing schedule.",
            "pending",
        )
    if action == "reschedule" and not requested_slot:
        return finish(
            "clarification",
            "Reschedule needs a specific service window.",
            "pending",
        )

    slot = requested_slot or visit["slot"]
    choices = available(data, date, exclude_id=visit["id"])
    matches = [choice for choice in choices if choice[1] == slot]
    if not matches:
        output["alternatives"] = sorted({s for _, s in choices if s != slot}, key=SLOTS.index)
        return finish(
            "slot_full",
            "Requested window is full; offer available alternatives without changing reservation.",
            "pending",
        )
    if not details.appliance_problem or not details.landmark:
        return finish(
            "clarification",
            "Collect appliance problem and address landmark before confirming.",
            "pending",
        )

    # Keep the originally assigned technician when free; otherwise pick deterministically.
    match = next((choice for choice in matches if choice[0] == old[0]), matches[0])
    visit.update(
        technician_id=match[0],
        slot=match[1],
        problem=details.appliance_problem,
        landmark=details.landmark,
        status="confirmed",
    )
    if match != old:
        output["waitlist_filled"] = fill_freed_slot(data, date, *old)
        return finish(
            "rescheduled",
            "Confirmed exact replacement; previous slot released and waitlist checked.",
        )
    return finish(
        "confirmed",
        "Complete details collected; original service window confirmed.",
    )
