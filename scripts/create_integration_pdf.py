"""Generate a one-page integration design with editable source in Markdown."""
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph
from reportlab.lib.enums import TA_LEFT

ROOT=Path(__file__).resolve().parents[1]
P=ROOT/"docs/integration-design.pdf"
W,H=A4
c=canvas.Canvas(str(P),pagesize=A4)
c.setTitle("RepairFlow AI — One-page integration design")
c.setAuthor("Sumit Karkhile")
NAVY="#0f172a"; MUTED="#475569"; BLUE="#1d4ed8"; TEAL="#047857"
def fill(color): c.setFillColor(HexColor(color))
def text(x,y,s,size=11,color=NAVY,bold=False):
    fill(color); c.setFont("Helvetica-Bold" if bold else "Helvetica",size); c.drawString(x,y,s)
def rect(x,y,w,h,color,border=None):
    fill(color)
    c.setStrokeColor(HexColor(border or color)); c.roundRect(x,y,w,h,8,stroke=1,fill=1)
def para(x,top,w,s,size=9.5,color=NAVY,bold=False):
    style=ParagraphStyle("p",fontName="Helvetica-Bold" if bold else "Helvetica",fontSize=size,
      leading=size*1.35,textColor=HexColor(color),alignment=TA_LEFT)
    p=Paragraph(s,style); _,height=p.wrap(w,1000); p.drawOn(c,x,top-height)
    return top-height
def arrow(x1,y1,x2,y2,label=None):
    c.setStrokeColor(HexColor("#64748b")); c.setLineWidth(1.3); c.line(x1,y1,x2,y2)
    import math
    a=math.atan2(y2-y1,x2-x1); p=c.beginPath(); p.moveTo(x2,y2)
    p.lineTo(x2-6*math.cos(a-.45),y2-6*math.sin(a-.45)); p.lineTo(x2-6*math.cos(a+.45),y2-6*math.sin(a+.45)); p.close()
    fill("#64748b"); c.drawPath(p,fill=1,stroke=0)
def node(x,y,w,h,title,desc,bg,border):
    rect(x,y,w,h,bg,border)
    text(x+11,y+h-17,title,10,NAVY,True)
    para(x+11,y+h-25,w-22,desc,8.1,MUTED)
rect(0,H-107,W,107,NAVY)
text(35,H-35,"REPAIRFLOW AI",11,"#93c5fd",True)
text(35,H-65,"Booking platform integration",22,"#ffffff",True)
text(35,H-87,"Proposed design  |  Text simulator → existing service operations",10,"#cbd5e1")
text(35,708,"SYSTEM INTERFACES",10,BLUE,True)
node(35,623,154,69,"Booking platform","Source of truth; visit events, customer consent and version.", "#f1f5f9","#cbd5e1")
node(219,623,154,69,"Confirmation service","Signed API / webhook adapter; LangGraph + LangChain.", "#dbeafe","#93c5fd")
node(403,623,157,69,"Telephony / human","DTMF, speech, no-answer events; coordinator handoff.", "#fef3c7","#fcd34d")
arrow(189,658,219,658)
arrow(373,658,403,658)
node(109,518,171,72,"PostgreSQL","Relational data, slot constraint, transactional audit outbox.", "#e0f2fe","#7dd3fc")
node(315,518,171,72,"MongoDB","Transcripts, extracted JSON, decisions and handoff index.", "#d1fae5","#6ee7b7")
arrow(292,623,200,590)
arrow(280,554,315,554)
text(291,568,"outbox",7,MUTED)
text(35,491,"API & EVENTS",10,BLUE,True)
y=para(35,478,525,"<b>POST /v1/calls</b> {visit_id, idempotency_key} → 202 + call_id; <b>GET /v1/calls/{id}</b> → status. Receive signed, timestamped <b>POST /v1/telephony/events</b> (answer, DTMF, transcript, no-answer). Booking webhooks upsert by event ID and version; scheduled job loads tomorrow's eligible visits.",9.6)
text(35,y-19,"DATA CONTRACT",10,BLUE,True)
y=para(35,y-32,525,"<b>PostgreSQL:</b> customers, visits, technicians, waiting_list, call_runs, call_responses, audit_outbox; final_schedule view. Partial UNIQUE index on technician, date, active slot. Extend with webhook_events and platform_outbox.<br/><b>MongoDB:</b> call_audits keyed by request_id, transcript, extracted_json, decision_logs and handoff index.",9.5)
text(35,y-20,"FAILURE HANDLING",10,BLUE,True)
y=para(35,y-33,525,"<b>Duplicate / stale:</b> idempotent result, signature + timestamp checks, version reconciliation. <b>No answer:</b> one consent-aware retry before the visit. <b>LLM timeout:</b> rules fallback. <b>Urgent or unknown:</b> human review. <b>DB conflict:</b> rollback, retain prior slot. <b>Mongo or platform outage:</b> durable outbox, retry with backoff and idempotent upsert. Monitor using LangSmith and alerting.",9.5)
rect(35,55,525,64,"#f1f5f9","#cbd5e1")
text(47,101,"SCOPE & PRIVACY",9,TEAL,True)
para(47,94,500,"Integration endpoints, actual calls, dispatcher, authentication and external notifications are design-only. Demo uses mock data. Production requires consent, role-based access, encryption and retention rules; never trace unredacted real customer data.",8.8)
text(35,31,"Shramii AI/ML internship assignment • Sumit Karkhile",8,MUTED)
c.showPage(); c.save()
