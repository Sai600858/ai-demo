from .models import SLOTS, tomorrow

def fixture(service_date=None):
    day = service_date or tomorrow()
    techs = [
        {"id":"T01", "name":"Asha Patil"},
        {"id":"T02", "name":"Ravi Jadhav"},
        {"id":"T03", "name":"Neha Shah"},
    ]
    names = ["Anaya", "Kabir", "Meera", "Arjun", "Diya", "Ishaan", "Riya",
             "Aarav", "Sana", "Dev", "Nisha", "Om", "Tara", "Vikram"]
    customers = [{"id":f"C{i:02}", "name":name, "phone":f"MOCK-{i:02}",
                  "opt_out":False} for i,name in enumerate(names,1)]
    appliances = ["Washing machine", "Refrigerator", "Microwave", "AC", "Mixer",
                  "Refrigerator", "Washing machine", "AC", "Microwave", "Mixer"]
    visits = []
    for i in range(10):
        # All three technicians occupied during the first 3 windows; T01 also at 16:00.
        visits.append({"id":f"V{i+1:02}", "customer_id":customers[i]["id"],
                       "technician_id":techs[i%3]["id"], "service_date":day,
                       "slot":SLOTS[i//3], "appliance":appliances[i],
                       "status":"booked", "problem":None, "landmark":None})
    waitlist = [{"id":f"W{i+1:02}", "customer_id":customers[10+i]["id"],
                 "service_date":day, "preferred_slot":None if i in (0,2) else SLOTS[i],
                 "appliance":["AC","Refrigerator","Mixer","Washing machine"][i],
                 "priority":i+1, "status":"waiting", "auto_accept":True} for i in range(4)]
    return {"customers":customers,"technicians":techs,"visits":visits,"waitlist":waitlist}
