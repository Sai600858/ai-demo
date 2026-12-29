CREATE TABLE IF NOT EXISTS customers (
    id text PRIMARY KEY,
    name text NOT NULL,
    phone text NOT NULL UNIQUE,
    opt_out boolean NOT NULL DEFAULT false
);

CREATE TABLE IF NOT EXISTS technicians (
    id text PRIMARY KEY,
    name text NOT NULL
);

CREATE TABLE IF NOT EXISTS visits (
    id text PRIMARY KEY,
    customer_id text NOT NULL REFERENCES customers(id),
    technician_id text NOT NULL REFERENCES technicians(id),
    service_date date NOT NULL,
    slot text NOT NULL CHECK (slot IN ('09:00-11:00', '11:00-13:00', '14:00-16:00', '16:00-18:00')),
    appliance text NOT NULL,
    status text NOT NULL CHECK (status IN ('booked', 'confirmed', 'pending', 'human_review', 'cancelled', 'waitlist_booked')),
    problem text,
    landmark text
);

-- A pending or escalated visit retains the original reservation; only cancelled frees it.
CREATE UNIQUE INDEX IF NOT EXISTS one_technician_slot
    ON visits(technician_id, service_date, slot) WHERE status <> 'cancelled';
CREATE UNIQUE INDEX IF NOT EXISTS one_customer_visit
    ON visits(customer_id, service_date) WHERE status <> 'cancelled';
CREATE INDEX IF NOT EXISTS idx_visits_date_status
    ON visits(service_date, status);

CREATE TABLE IF NOT EXISTS waiting_list (
    id text PRIMARY KEY,
    customer_id text NOT NULL REFERENCES customers(id),
    service_date date NOT NULL,
    preferred_slot text CHECK (preferred_slot IN ('09:00-11:00', '11:00-13:00', '14:00-16:00', '16:00-18:00')),
    appliance text NOT NULL,
    priority integer NOT NULL,
    status text NOT NULL CHECK (status IN ('waiting', 'booked')),
    auto_accept boolean NOT NULL DEFAULT false,
    UNIQUE(customer_id, service_date)
);

CREATE INDEX IF NOT EXISTS idx_waitlist_date_status_priority
    ON waiting_list(service_date, status, priority);

CREATE TABLE IF NOT EXISTS call_runs (
    request_id text PRIMARY KEY,
    visit_id text NOT NULL REFERENCES visits(id),
    fingerprint text NOT NULL,
    terminal_status text NOT NULL,
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS call_responses (
    request_id text NOT NULL REFERENCES call_runs(request_id),
    sequence integer NOT NULL,
    response text NOT NULL,
    response_type text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(request_id, sequence)
);

CREATE TABLE IF NOT EXISTS audit_outbox (
    request_id text PRIMARY KEY REFERENCES call_runs(request_id),
    document jsonb NOT NULL,
    attempts integer NOT NULL DEFAULT 0,
    last_error text,
    delivered_at timestamptz
);

ALTER TABLE audit_outbox ADD COLUMN IF NOT EXISTS attempts integer NOT NULL DEFAULT 0;
ALTER TABLE audit_outbox ADD COLUMN IF NOT EXISTS last_error text;

CREATE INDEX IF NOT EXISTS idx_audit_outbox_pending
    ON audit_outbox(request_id) WHERE delivered_at IS NULL;

CREATE OR REPLACE VIEW final_schedule AS
    SELECT
        v.service_date,
        t.id AS technician_id,
        t.name AS technician,
        v.slot,
        v.id AS visit_id,
        c.name AS customer,
        v.appliance,
        v.status
    FROM visits v
    JOIN technicians t ON v.technician_id = t.id
    JOIN customers c ON v.customer_id = c.id
    WHERE v.status <> 'cancelled';
