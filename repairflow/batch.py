"""Optional mock batch: one simulated call for each of the original 10 visits."""
from uuid import uuid4
from .graph import RepairFlow
from .models import CallRequest
from .extraction import Extractor

FIXTURE_REPLIES={
    "V01":["1","Problem: not spinning; Landmark: City Mall; keep my booked slot"],
    "V02":["2"],
    "V03":["3","समस्या: चालू नहीं; लैंडमार्क: शिवाजी चौक; 16:00-18:00"],
    "V04":["7"],
    "V05":["<NO_ANSWER>"],
    "V06":["1","Actually, I will not be home"],
    "V07":["3","Come sometime after lunch, maybe"],
    "V08":["1","There is a burning smell"],
    "V09":["1","How much will the repair cost?"],
    "V10":["1","Do not call me again"],
}

def run_batch(store):
    flow=RepairFlow(store,Extractor("rules"))
    data=store.snapshot()
    ids=[v["id"] for v in data["visits"] if v["id"] in FIXTURE_REPLIES]
    output=[]
    for vid in ids:
        request=CallRequest(visit_id=vid,responses=FIXTURE_REPLIES[vid],request_id=f"batch-{uuid4()}")
        r=flow.run(request)
        output.append({"visit_id":vid,"status":r["status"],"reason":r["reason"],
                       "handoff":r["handoff"],"waitlist_filled":r["waitlist_filled"]})
    return output
