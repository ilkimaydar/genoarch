-- DRAFT. NOT RUN on any database (UNVERIFIED): written from the specification text and checked by reading only. It contains no data.
-- Plan R13-06, SF1 task 2 (the governance table) and the purge tombstone of SF1 task 9. It mirrors the in-process behaviour of
-- genoarch_governance_ext.governance_table and genoarch_governance_ext.purge. The gov.purge_receipt table is the one in the SF2 draft schema and is not redefined here.
-- Open points for the A10 owner: the role names, the grants, and whether the ids stay text (platform ids) or become uuid (spec conflict, see the README).

CREATE SCHEMA IF NOT EXISTS gov;

CREATE TABLE gov.governance_record (
    governance_id   text        NOT NULL,
    record_version  integer     NOT NULL CHECK (record_version >= 1),
    case_id         text        NOT NULL,
    created_at      timestamptz NOT NULL,
    status          text        NOT NULL CHECK (status IN ('draft', 'active', 'suspended', 'expired', 'revoked', 'closed')),
    record_body     jsonb       NOT NULL,
    prev_hash       text        CHECK (prev_hash IS NULL OR prev_hash ~ '^[0-9a-f]{64}$'),
    entry_hash      text        NOT NULL CHECK (entry_hash ~ '^[0-9a-f]{64}$'),
    PRIMARY KEY (governance_id, record_version),
    UNIQUE (entry_hash)
);
CREATE INDEX governance_record_case_idx ON gov.governance_record (case_id, record_version DESC);

-- Insert only: no UPDATE, DELETE or TRUNCATE for any role. A trigger that raises, not a rule that does nothing (SF2 change request CR2).
CREATE FUNCTION gov.governance_record_refuse() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'the governance table accepts inserts only' USING ERRCODE = 'insufficient_privilege';
END;
$$;
CREATE TRIGGER governance_record_no_change BEFORE UPDATE OR DELETE ON gov.governance_record
    FOR EACH ROW EXECUTE FUNCTION gov.governance_record_refuse();
CREATE TRIGGER governance_record_no_truncate BEFORE TRUNCATE ON gov.governance_record
    FOR EACH STATEMENT EXECUTE FUNCTION gov.governance_record_refuse();
REVOKE ALL ON gov.governance_record FROM PUBLIC;

-- The version in force: the highest record_version of a governance id.
CREATE VIEW gov.governance_head AS
SELECT DISTINCT ON (governance_id) *
FROM gov.governance_record
ORDER BY governance_id, record_version DESC;

-- The version in force at a moment (SF1 section 6). A purged case has no replay: its rows are gone and only the tombstone remains.
CREATE FUNCTION gov.governance_as_of(p_governance_id text, p_moment timestamptz) RETURNS SETOF gov.governance_record
LANGUAGE sql STABLE AS $$
    SELECT * FROM gov.governance_record
    WHERE governance_id = p_governance_id AND created_at <= p_moment
    ORDER BY record_version DESC
    LIMIT 1;
$$;

-- What remains after a purge: ids, a reason code, the last governance hash and a digest. No content.
CREATE TABLE gov.tombstone (
    case_id           text        PRIMARY KEY,
    governance_hash   text        CHECK (governance_hash IS NULL OR governance_hash ~ '^[0-9a-f]{64}$'),
    purged_at         timestamptz NOT NULL,
    receipt_id        text        NOT NULL,
    reason_code       text        NOT NULL CHECK (reason_code IN ('retention_expired', 'withdrawn', 'account_deleted', 'manual_purge')),
    policy_version    text        NOT NULL,
    backup_clear_by   timestamptz NOT NULL,
    tombstone_digest  text        NOT NULL CHECK (tombstone_digest ~ '^[0-9a-f]{64}$')
);
ALTER TABLE gov.governance_record ENABLE ROW LEVEL SECURITY;
ALTER TABLE gov.tombstone ENABLE ROW LEVEL SECURITY;
