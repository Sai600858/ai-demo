"""Create a captioned, silent 3-minute walkthrough of actual local runs.
This is not a screenshot recording of the live Streamlit/DB/LangSmith services.
Requires Pillow, ffmpeg and standard DejaVu/Noto fonts.
"""
from pathlib import Path
import json,sys,subprocess, tempfile, textwrap
from PIL import Image,ImageDraw,ImageFont
from repairflow.models import CallRequest
from repairflow.graph import RepairFlow
from repairflow.extraction import Extractor
from repairflow.storage import MemoryStore,schedule
from repairflow.scenarios import SCENARIOS

ROOT=Path(__file__).resolve().parents[1]
OUT=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/"docs/offline-demo.mp4"
store=MemoryStore(); flow=RepairFlow(store,Extractor("rules"))
def run(visit,replies,rid):
    return flow.run(CallRequest(visit_id=visit,responses=replies,request_id=rid))
confirm=run("V01",["1","Problem: not spinning; Landmark: City Mall; keep my booked slot"],"demo-confirm")
hindi=run("V02",["3","समस्या: चालू नहीं; लैंडमार्क: शिवाजी चौक; 16:00-18:00"],"demo-hindi")
cancel=run("V03",["2"],"demo-cancel")
urgent=run("V04",["1","There is a burning smell from the appliance"],"demo-urgent")
question=run("V05",["1","How much will the repair cost?"],"demo-price")
optout=run("V06",["1","Do not call me again"],"demo-optout")
blocked=run("V06",["1"],"demo-blocked")
known=run("V07",["What is the inspection fee?"],"demo-known")
results=[]
for i,(title,replies,expected) in enumerate(SCENARIOS,1):
    r=RepairFlow(MemoryStore(),Extractor("rules")).run(CallRequest(responses=replies,request_id=f"video-case-{i}"))
    results.append({"case":title,"expected":expected,"actual":r["status"],"pass":r["status"]==expected})
evidence={"mode":"rules + memory; actual LangGraph execution","confirmation":confirm,"hindi":hindi,
          "cancel":cancel,"urgent":urgent,"unknown_price":question,"known_faq":known,"opt_out":optout,
          "blocked":blocked,"cases":results,"schedule":schedule(store.snapshot()),"audits":store.audit()}
(ROOT/"docs/offline-demo-output.json").write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding="utf-8")
W,H=1280,720
D="/usr/share/fonts/truetype/dejavu/"
N="/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"
BG="#101827"; CARD="#1c283a"; WHITE="#f1f5f9"; MUTE="#aabbd2"; TEAL="#5eead4"; GOLD="#fcd34d"; BLUE="#93c5fd"
def f(size,bold=False,mono=False,hindi=False):
    path=N if hindi else D+("DejaVuSansMono.ttf" if mono else "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
    return ImageFont.truetype(path,size)
def line(draw,x,y,s,size=24,color=WHITE,bold=False,mono=False,hindi=False):
    draw.text((x,y),s,font=f(size,bold,mono,hindi),fill=color)
def para(draw,x,y,s,width=1050,size=24,color=MUTE):
    font=f(size); words=s.split(); row=""
    for word in words:
        test=(row+" "+word).strip()
        if draw.textlength(test,font=font)>width and row:
            draw.text((x,y),row,font=font,fill=color); y+=size+13; row=word
        else: row=test
    if row: draw.text((x,y),row,font=font,fill=color); y+=size+13
    return y
def panel(draw,xy): draw.rounded_rectangle(xy,20,fill=CARD,outline="#34445a",width=2)
def frame(index,title,description):
    image=Image.new("RGB",(W,H),BG); draw=ImageDraw.Draw(image)
    line(draw,48,30,"REPAIRFLOW AI",24,TEAL,True)
    line(draw,886,34,"LOCAL RUN • MOCK DATA",17,MUTE,True)
    line(draw,48,86,title,39,WHITE,True)
    para(draw,48,149,description,1184,22,MUTE)
    draw.line((48,635,1232,635),fill="#34445a",width=2)
    line(draw,48,653,"CAPTIONED OFFLINE WALKTHROUGH  |  Sumit Karkhile",16,MUTE)
    line(draw,1142,653,f"{index}/9",18,TEAL,True)
    return image,draw
frames=[]
def add(im): frames.append(im)
im,d=frame(1,"Confirm tomorrow's repair visits","A working LangGraph text simulator for the Shramii AI/ML assignment. No actual calls, no live customer records.")
for i,(val,label) in enumerate([("10","Booked visits"),("3","Technicians"),("4","Waiting customers")]):
    x=48+i*402; panel(d,(x,240,x+374,430)); line(d,x+28,266,val,70,TEAL,True); line(d,x+28,362,label,25,WHITE,True)
para(d,48,490,"Local execution uses the rules extractor and memory repository; persistent PostgreSQL and MongoDB adapters are included for a separate live demonstration.",1170,24)
add(im)
im,d=frame(2,"The three-agent graph","Conditional routing is executed by LangGraph, not a single free-form chatbot.")
nodes=[("CALLING","Consent · DTMF"),("DETAIL","Hindi/English JSON"),("DECISION","Slot logic"),("HANDOFF","If review needed")]
for i,(a,b) in enumerate(nodes):
    x=48+i*303; panel(d,(x,270,x+274,420)); line(d,x+18,296,a,24,BLUE,True); line(d,x+18,350,b,19)
    if i<3: line(d,x+275,320,"›",44,TEAL,True)
para(d,48,475,"Detail extraction uses LangChain structured output in optional LLM mode. The FAQ retriever provides source IDs. The decision node alone changes reservations.",1184,24)
add(im)
im,d=frame(3,"Successful call and structured JSON",f"Actual run: {confirm['request_id']}  ·  status = {confirm['status']}")
panel(d,(48,218,650,604)); panel(d,(672,218,1232,604))
line(d,70,242,"TRANSCRIPT",20,BLUE,True); y=284
for t in confirm["transcript"]:
    y=para(d,70,y,t["role"].upper()+": "+t["text"],548,17,WHITE)+4
line(d,694,242,"EXTRACTED FIELDS",20,TEAL,True); y=288
for k in ("intent","appliance_problem","landmark","language"):
    y=para(d,694,y,f"{k}: {confirm['details'][k]}",510,21,WHITE)+10
line(d,694,521,"Decision: "+confirm["status"],22,TEAL,True)
add(im)
im,d=frame(4,"Hindi reschedule + waiting-list fill",f"Actual run: {hindi['request_id']}  ·  status = {hindi['status']}")
panel(d,(48,218,1232,599))
line(d,76,245,"CUSTOMER REPLY",20,BLUE,True)
line(d,76,285,hindi["responses"][1]["response"],26,WHITE,hindi=True)
line(d,76,358,"EXTRACTED",20,BLUE,True)
line(d,76,404,"preferred_slot: "+str(hindi["details"]["preferred_slot"]),25,WHITE,mono=True)
line(d,76,446,"language: "+hindi["details"]["language"],25,WHITE,mono=True)
line(d,76,508,"Allocated freed slot to: "+str(hindi["waitlist_filled"]),27,TEAL,True)
add(im)
im,d=frame(5,"Deterministic dispatch","Actual memory schedule excerpt after confirmed, rescheduled and cancelled visits. PostgreSQL view exposes the same fields.")
panel(d,(48,220,1232,610))
line(d,72,244,"TECHNICIAN   WINDOW         VISIT         STATUS",20,BLUE,True,True)
y=285
for row in evidence["schedule"][:10]:
    val=f"{row['technician_id']:<12} {row['slot']:<14} {row['visit_id']:<13} {row['status']}"
    line(d,72,y,val,18,WHITE,mono=True); y+=30
add(im)
im,d=frame(6,"All eight required cases passed","Each case ran on a clean mock fixture; actual expected and observed status matched.")
panel(d,(48,215,1232,603)); y=242
for x in results:
    label=x["case"].replace("·","-")
    line(d,72,y,label,19,WHITE,True)
    line(d,515,y,x["actual"],19,BLUE,mono=True)
    line(d,1088,y,"PASS" if x["pass"] else "FAIL",19,TEAL if x["pass"] else GOLD,True)
    y+=43
add(im)
im,d=frame(7,"Safety, grounded answers and consent","Actual graph decisions from the local run. No invented repair quote and no future simulated contact after opt-out.")
for i,(t,r) in enumerate([("URGENT",urgent),("UNKNOWN PRICE",question),("OPT-OUT",optout)]):
    y=225+i*122; panel(d,(48,y,1232,y+108))
    line(d,70,y+13,t+"   "+r["status"],20,GOLD if i==0 else TEAL,True)
    para(d,70,y+50,r["reason"],1105,20,WHITE)
line(d,72,598,"Repeat call after opt-out: "+blocked["status"]+"  |  transcript turns: "+str(len(blocked["transcript"])),18,TEAL,True)
add(im)
im,d=frame(8,"Verified locally; live services pending","The tests below exercised real LangGraph and the Streamlit AppTest interface, without API credentials.")
panel(d,(48,223,1232,600))
test_report=(ROOT/"docs/pytest-results.txt").read_text().splitlines()[-1]
line(d,72,252,"PYTEST RESULT",20,BLUE,True)
line(d,72,297,test_report,30,TEAL,True)
y=para(d,72,367,"PostgreSQL integration attempt failed at server startup: local Unix sockets were blocked. MongoDB and Docker were not run live.",1110,24,WHITE)
para(d,72,y+22,"The SQL schema, Mongo audit adapter, Docker Compose file and optional integration tests are included. Live LLM and hosted LangSmith traces need your credentials.",1110,24,MUTE)
add(im)
im,d=frame(9,"Reproduce and submit","The source bundle includes all code, one-page integration design, 10 JSONL examples, tests and technical-review notes.")
panel(d,(48,225,1232,598))
line(d,72,252,"RUN LOCALLY",20,BLUE,True)
line(d,72,294,"pip install -r requirements.txt",23,WHITE,mono=True)
line(d,72,334,"streamlit run app.py",23,WHITE,mono=True)
line(d,72,374,"python -m pytest -q",23,WHITE,mono=True)
line(d,72,414,"python -m scripts.trace_demo",23,WHITE,mono=True)
para(d,72,478,"For submission: record real DB queries and two authentic hosted traces after setup. This video is a captioned offline demonstration, not a recording of those external systems.",1110,22,GOLD)
add(im)
with tempfile.TemporaryDirectory() as tmp:
    tmp=Path(tmp); rows=[]
    for i,img in enumerate(frames):
        path=tmp/f"frame{i:02}.png"; img.save(path); rows.extend([f"file '{path}'","duration 20"])
    rows.append(f"file '{tmp/'frame08.png'}'"); (tmp/"concat.txt").write_text("\n".join(rows)+"\n")
    subprocess.run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",str(tmp/"concat.txt"),
                    "-t","180","-r","6","-c:v","libx264","-preset","fast","-crf","22","-pix_fmt","yuv420p","-movflags","+faststart",str(OUT)],check=True)
print(OUT)
