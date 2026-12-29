// MongoDB demo queries for RepairFlow AI (run in: mongosh repairflow)

// 1. Inspect one saved call audit document.
db.call_audits.findOne();

// 2. List all cases escalated to a human coordinator.
db.call_audits.find(
  { handoff: true },
  { visit_id: 1, decision: 1, extracted_json: 1, created_at: 1 }
).sort({ created_at: -1 });

// 3. Verify document count and confirm no duplicate request_id (_id) entries.
db.call_audits.countDocuments();
