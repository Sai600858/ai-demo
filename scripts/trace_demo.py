"""Create real LangSmith traces only when explicitly configured. Never fabricates URLs."""
import os,sys,uuid
from dotenv import load_dotenv
from langsmith import Client,trace
from langsmith.run_helpers import tracing_context
from repairflow.graph import RepairFlow
from repairflow.models import CallRequest
from repairflow.storage import MemoryStore

def main():
    load_dotenv()
    if not os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGSMITH_TRACING","").lower()!="true":
        sys.exit("Set LANGSMITH_API_KEY and LANGSMITH_TRACING=true in .env before running. No traces created.")
    client=Client()
    project=os.getenv("LANGSMITH_PROJECT","repairflow-ai")
    from repairflow.extraction import Extractor
    with tracing_context(enabled=True,client=client,project_name=project):
        for kind,fail in [("success",False),("failure",True)]:
            ref=uuid.uuid4()
            try:
                with trace(name=f"RepairFlow {kind} demo",run_type="chain",run_id=ref,client=client,project_name=project,
                           inputs={"scenario":kind,"mock_data":True}) as rt:
                    result=RepairFlow(MemoryStore(),Extractor()).run(CallRequest(
                        request_id=str(uuid.uuid4()),responses=["1","Problem: not spinning; Landmark: City Mall; keep my booked slot"],inject_failure=fail))
                    rt.end(outputs={"status":result["status"]})
            except RuntimeError as exc:
                if not fail or "Intentional synthetic failure" not in str(exc): raise
            client.flush()
            # Read the actual uploaded run before reporting its real URL.
            run=client.read_run(ref)
            print(f"{kind}: {client.get_run_url(run=run)} (error={bool(run.error)})")
            if bool(run.error)!=fail: raise SystemExit("Unexpected trace status")
if __name__=="__main__": main()
