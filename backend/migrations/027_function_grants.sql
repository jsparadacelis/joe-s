-- SEC-2: Supabase grants EXECUTE on every new function in `public` to `anon`, `authenticated`
-- and `service_role`. `resolve_member` is SECURITY DEFINER and activates pending invitations,
-- so those direct grants exposed it through /rest/v1/rpc. Remove the grants from the functions
-- that do not need them and stop future functions of this migrator from getting them.
--
-- The migrator (`postgres` in Supabase) is not a superuser and `resolve_member` belongs to
-- `rgb_member_resolver`, not to the migrator. A REVOKE must run with the owner's privileges;
-- `SET LOCAL ROLE` inside the block does that for the current transaction and `RESET ROLE`
-- restores the migrator afterwards.

-- Global ALTER DEFAULT PRIVILEGES updates one shared pg_default_acl tuple for the migrator role.
-- Serialize the whole migration transaction with any other run of 027 (and with tests that
-- reset roles/default privileges) so concurrent applies wait instead of hitting "tuple
-- concurrently updated" or a duplicate key. The transaction-scoped lock is released at commit.
-- Keep this key in sync with backend/tests/support/privileges.py.
SELECT pg_advisory_xact_lock(hashtext('rgb_function_grants_027'));

DO $$
DECLARE
    fn regprocedure := format('%I.resolve_member(text, text)', current_schema())::regprocedure;
    fn_owner text;
    api_role text;
BEGIN
    SELECT pg_get_userbyid(proowner) INTO fn_owner FROM pg_proc WHERE oid = fn::oid;
    IF fn_owner <> current_user THEN
        EXECUTE format('SET LOCAL ROLE %I', fn_owner);
    END IF;

    EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM PUBLIC', fn);

    -- `anon`, `authenticated` and `service_role` only exist on Supabase; local and CI do not.
    FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = api_role) THEN
            EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM %I', fn, api_role);
        END IF;
    END LOOP;

    EXECUTE 'RESET ROLE';
END
$$;

-- Auxiliary functions: migrations, CI checks and triggers do not need EXECUTE for the API
-- roles. Trigger functions are invoked by the trigger machinery without checking the
-- triggering user's EXECUTE privilege.
DO $$
DECLARE
    fn record;
    api_role text;
BEGIN
    FOR fn IN
        SELECT format(
            '%I.%I(%s)', n.nspname, p.proname, pg_get_function_identity_arguments(p.oid)
        ) AS signature
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = current_schema()
          AND p.proname = ANY (
              ARRAY[
                  'protect_study_table',
                  'tables_without_rls',
                  'reject_audit_alteration',
                  'reject_alteration',
                  'audit_events_set_created_at',
                  'app_study_id'
              ]
          )
    LOOP
        EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM PUBLIC', fn.signature);
        FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = api_role) THEN
                EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM %I', fn.signature, api_role);
            END IF;
        END LOOP;
    END LOOP;

    -- RLS policies call app_study_id() as the querying role; resolve_member runs as its owner.
    FOR fn IN
        SELECT format(
            '%I.%I(%s)', n.nspname, p.proname, pg_get_function_identity_arguments(p.oid)
        ) AS signature
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = current_schema() AND p.proname = 'app_study_id'
    LOOP
        FOREACH api_role IN ARRAY ARRAY['rgb_app', 'rgb_api', 'rgb_member_resolver'] LOOP
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = api_role) THEN
                EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO %I', fn.signature, api_role);
            END IF;
        END LOOP;
    END LOOP;
END
$$;

-- Future functions created by the migrator in this schema must not receive EXECUTE either.
DO $$
DECLARE
    owner_role text := current_user;
    schema_name text := current_schema();
    api_role text;
BEGIN
    -- PUBLIC EXECUTE on functions is part of PostgreSQL's built-in global default and a
    -- schema-scoped REVOKE of it is a no-op; revoke it at the global default level too.
    EXECUTE format(
        'ALTER DEFAULT PRIVILEGES FOR ROLE %I '
        'REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC',
        owner_role
    );
    EXECUTE format(
        'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA %I '
        'REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC',
        owner_role, schema_name
    );
    FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = api_role) THEN
            EXECUTE format(
                'ALTER DEFAULT PRIVILEGES FOR ROLE %I '
                'REVOKE EXECUTE ON FUNCTIONS FROM %I',
                owner_role, api_role
            );
            EXECUTE format(
                'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA %I '
                'REVOKE EXECUTE ON FUNCTIONS FROM %I',
                owner_role, schema_name, api_role
            );
        END IF;
    END LOOP;
END
$$;

-- Fail the migration instead of leaving any function in the schema exposed if a REVOKE did
-- not apply.
DO $$
DECLARE
    fn record;
    api_role text;
BEGIN
    FOR fn IN
        SELECT
            p.oid,
            format(
                '%I.%I(%s)', n.nspname, p.proname, pg_get_function_identity_arguments(p.oid)
            ) AS signature
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = current_schema()
    LOOP
        IF EXISTS (
            SELECT 1
            FROM pg_proc p,
                 aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a
            WHERE p.oid = fn.oid
              AND a.grantee = 0
              AND a.privilege_type = 'EXECUTE'
        ) THEN
            RAISE EXCEPTION 'PUBLIC still has EXECUTE on function %', fn.signature;
        END IF;

        FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = api_role)
               AND has_function_privilege(api_role, fn.oid, 'EXECUTE') THEN
                RAISE EXCEPTION 'role % still has EXECUTE on function %', api_role, fn.signature;
            END IF;
        END LOOP;
    END LOOP;
END
$$;
