-- Audit hardening (RGB-5 review): the database sets the event date, and the API logs in as a
-- role that owns nothing.

-- The event date is always the database's clock: whatever the caller sends is overwritten,
-- for every role (the owner included), so no one can backdate or postdate an event.
CREATE OR REPLACE FUNCTION audit_events_set_created_at() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.created_at := now();
    RETURN NEW;
END
$$;

CREATE TRIGGER audit_events_set_created_at
    BEFORE INSERT ON audit_events
    FOR EACH ROW EXECUTE FUNCTION audit_events_set_created_at();

-- Login role for the API. The owner of a table (or a superuser) can disable or drop its
-- triggers, so if the API logged in as the owner it could switch off the immutability
-- trigger. `rgb_api` owns nothing and has no rights of its own (NOINHERIT): it only reaches
-- data through `SET LOCAL ROLE rgb_app`, which every API transaction already does.
-- No password here: it is set by hand in production and never stored in the repo.
-- Roles are cluster-wide while migrations run once per schema, hence IF NOT EXISTS.
-- Schema USAGE only lets it look names up (PUBLIC already has it on `public` in production);
-- without it any statement fails with "does not exist" instead of a clear permission error.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rgb_api') THEN
        CREATE ROLE rgb_api LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
    IF NOT pg_has_role('rgb_api', 'rgb_app', 'MEMBER') THEN
        GRANT rgb_app TO rgb_api;
    END IF;
    EXECUTE format('GRANT USAGE ON SCHEMA %I TO rgb_api', current_schema());
END
$$;
