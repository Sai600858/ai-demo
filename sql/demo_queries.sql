-- 1. Tomorrow's final schedule grouped/ordered by technician and slot (IST).
SELECT service_date, technician_id, technician, slot, visit_id, customer, appliance, status
FROM final_schedule
WHERE service_date = ((now() AT TIME ZONE 'Asia/Kolkata')::date + 1)
ORDER BY technician_id, slot;

-- 2. Open (unbooked) technician slots for tomorrow.
SELECT t.id AS technician_id, t.name AS technician, s.slot
FROM technicians t
CROSS JOIN (VALUES ('09:00-11:00'), ('11:00-13:00'), ('14:00-16:00'), ('16:00-18:00')) AS s(slot)
WHERE NOT EXISTS (
    SELECT 1 FROM visits v
    WHERE v.technician_id = t.id
      AND v.slot = s.slot
      AND v.service_date = ((now() AT TIME ZONE 'Asia/Kolkata')::date + 1)
      AND v.status <> 'cancelled'
)
ORDER BY s.slot, t.id;

-- 3. Stored call responses including invalid keys, no answer, and free text.
SELECT request_id, sequence, response_type, response, created_at
FROM call_responses
ORDER BY created_at, sequence;

-- 4. Waiting-list allocation status.
SELECT w.id, c.name AS customer, w.appliance, w.preferred_slot, w.priority, w.status, w.auto_accept
FROM waiting_list w
JOIN customers c ON w.customer_id = c.id
ORDER BY w.priority, w.id;

-- 5. Undelivered MongoDB audit outbox entries (with retry count and error class).
SELECT request_id, attempts, last_error, delivered_at
FROM audit_outbox
WHERE delivered_at IS NULL
ORDER BY request_id;
