-- SYNTHETIC, not a real person. Reduced A10-shaped DDL with the problems that SF2 section 4.3 lists; used only as lint input, never run.
CREATE TABLE case_record (id uuid PRIMARY KEY, label text, created_at timestamptz);
CREATE TABLE run (id uuid PRIMARY KEY, case_id uuid REFERENCES case_record(id) ON DELETE CASCADE);
CREATE TABLE prov_event (id bigint PRIMARY KEY, run_id uuid NOT NULL REFERENCES run(id));
CREATE TABLE audit_entry (id bigint PRIMARY KEY, action text, before jsonb, after jsonb);
CREATE TABLE api_cache (id bigint PRIMARY KEY, params jsonb, ttl_days integer);
CREATE RULE audit_no_update AS ON UPDATE TO audit_entry DO INSTEAD NOTHING;
