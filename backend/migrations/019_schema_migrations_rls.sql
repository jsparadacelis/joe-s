-- Supabase security advisor 0013 (rls_disabled_in_public): `schema_migrations` was published over
-- `/rest/v1` with Supabase's default grants, so anyone holding the public anon key could read it,
-- delete rows (a deploy would re-run those migrations) or insert names (a deploy would skip them).
--
-- RLS without any policy denies every row to everyone but the owner, and the migrator connects as
-- the owner, so it keeps working. RLS is not forced on purpose: forcing it would lock out the owner.
-- The grants are revoked too, so the table is not even visible to the API roles.

ALTER TABLE schema_migrations ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON schema_migrations FROM PUBLIC;

-- `anon` and `authenticated` only exist on Supabase; local and CI Postgres do not have them.
DO $$
DECLARE
    api_role text;
BEGIN
    FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = api_role) THEN
            EXECUTE format('REVOKE ALL ON schema_migrations FROM %I', api_role);
        END IF;
    END LOOP;
END
$$;
