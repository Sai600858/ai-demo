import argparse,json,uuid
from dotenv import load_dotenv
from .graph import RepairFlow
from .models import CallRequest
from .storage import MemoryStore,get_store,schedule
from .scenarios import SCENARIOS

def main():
    load_dotenv()
    p=argparse.ArgumentParser(description="RepairFlow AI text simulation")
    p.add_argument("--case",type=int,choices=range(1,9))
    p.add_argument("--batch",action="store_true",help="Process the original ten fixture visits using canned mock replies.")
    p.add_argument("--all",action="store_true",help="Run eight cases independently on fresh mock data.")
    p.add_argument("--visit",default="V01")
    p.add_argument("--reply",action="append",default=[])
    p.add_argument("--flush-outbox",action="store_true")
    p.add_argument("--schedule",action="store_true")
    p.add_argument("--audit",action="store_true")
    args=p.parse_args()
    if args.all:
        for i,(title,responses,expected) in enumerate(SCENARIOS,1):
            result=RepairFlow(MemoryStore()).run(CallRequest(visit_id="V01",responses=responses,request_id=f"case-{i}"))
            print(json.dumps({"case":title,"expected":expected,"actual":result["status"],"reason":result["reason"],"passed":result["status"]==expected,"handoff":result["handoff"],"alternatives":result["alternatives"]},ensure_ascii=False))
        return
    store=get_store()
    if args.batch:
        from .batch import run_batch
        print(json.dumps(run_batch(store),ensure_ascii=False,indent=2)); return
    if args.flush_outbox: print("Delivered:",store.flush()); return
    if args.schedule: print(json.dumps(schedule(store.snapshot()),ensure_ascii=False,indent=2)); return
    if args.audit: print(json.dumps(store.audit(),ensure_ascii=False,indent=2,default=str)); return
    replies=SCENARIOS[args.case-1][1] if args.case else args.reply
    r=RepairFlow(store).run(CallRequest(visit_id=args.visit,responses=replies,request_id=str(uuid.uuid4())))
    print(json.dumps(r,ensure_ascii=False,indent=2))
if __name__=="__main__": main()
