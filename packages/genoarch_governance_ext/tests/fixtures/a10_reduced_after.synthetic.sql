-- SYNTHETIC, not a real person. The same reduced DDL after the change requests: cascade, no rules, no copies, no params, row-level security on.
CREATE TABLE case_record (id uuid PRIMARY KEY, label text, created_at timestamptz);
CREATE TABLE run (id uuid PRIMARY KEY, case_id uuid REFERENCES case_record(id) ON DELETE CASCADE);
CREATE TABLE prov_event (id bigint PRIMARY KEY, run_id uuid NOT NULL REFERENCES run(id) ON DELETE CASCADE);
CREATE TABLE audit_entry (id bigint PRIMARY KEY, action text);
CREATE TABLE api_cache (id bigint PRIMARY KEY, params_hmac text, ttl_days integer);
ALTER TABLE case_record ENABLE ROW LEVEL SECURITY;
ALTER TABLE run ENABLE ROW LEVEL SECURITY;
ALTER TABLE prov_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_entry ENABLE ROW LEVEL SECURITY;
ALTER TABLE api_cache ENABLE ROW LEVEL SECURITY;
