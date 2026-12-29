from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo
from pydantic import BaseModel, Field

SLOTS = ("09:00-11:00", "11:00-13:00", "14:00-16:00", "16:00-18:00")
Intent = Literal["confirm", "cancel", "reschedule", "unavailable", "opt_out", "urgent", "question", "unknown"]

def tomorrow() -> str:
    return (datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)).isoformat()

class Details(BaseModel):
    intent: Intent = "unknown"
    appliance_problem: str | None = None
    landmark: str | None = None
    preferred_slot: Literal["09:00-11:00", "11:00-13:00", "14:00-16:00", "16:00-18:00"] | None = None
    vague_time: bool = False
    language: Literal["en", "hi", "mixed"] = "en"
    question: str | None = None
    urgent: bool = False
    opt_out: bool = False
    clarification_needed: list[str] = Field(default_factory=list)

class CallRequest(BaseModel):
    visit_id: str = "V01"
    responses: list[str] = Field(default_factory=list)
    request_id: str
    # Only supplied by failure demonstration script; never shown as customer input.
    inject_failure: bool = False
