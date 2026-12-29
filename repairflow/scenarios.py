"""Exact assignment case inputs and expected policy outcomes."""
SCENARIOS=[
 ("1 · Wrong key",["7"],"invalid_retry"),
 ("2 · No answer",["<NO_ANSWER>"],"retry"),
 ("3 · Confirmation withdrawn",["1","Actually, I will not be home"],"clarification"),
 ("4 · Vague timing",["Come sometime after lunch, maybe"],"clarification"),
 ("5 · Full slot",["3","Problem: not spinning; Landmark: near City Mall; 11:00-13:00"],"slot_full"),
 ("6 · Burning smell",["1","There is a burning smell from the appliance"],"urgent_handoff"),
 ("7 · Unknown repair cost",["1","How much will the repair cost?"],"human_handoff"),
 ("8 · Do not call",["1","Do not call me again"],"opt_out"),
]
