-- RGB-35: the preliminary package, exit deliverable of phase 3 (Anteproyecto). One draft row per
-- project, written by the team while the project is in phase 3. When promoting, the package is
-- copied into the phase 3 exit deliverable and frozen as version 1; this row stays as history.
CREATE TABLE preliminary_packages (
    study_id uuid NOT NULL REFERENCES studies (id),
    project_id uuid PRIMARY KEY,
    -- Ordered lists of texts (alternatives) and of http/https links (materiality and images).
    alternatives jsonb NOT NULL DEFAULT '[]'::jsonb
        CHECK (jsonb_typeof(alternatives) = 'array'),
    target_cost numeric(14, 2) CHECK (target_cost IS NULL OR target_cost > 0),
    materiality_links jsonb NOT NULL DEFAULT '[]'::jsonb
        CHECK (jsonb_typeof(materiality_links) = 'array'),
    client_approval_date date,
    -- Who recorded the approval: set by the server from the request, never by the client.
    client_approval_registered_by text,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT client_approval_together CHECK (
        (client_approval_date IS NULL AND client_approval_registered_by IS NULL)
        OR (
            client_approval_date IS NOT NULL
            AND btrim(coalesce(client_approval_registered_by, '')) <> ''
        )
    ),
    -- The project must belong to the same study: no row can cross studies.
    FOREIGN KEY (study_id, project_id) REFERENCES projects (study_id, id)
);

SELECT protect_study_table('preliminary_packages');

-- The draft is replaced in place (each change is audited), never deleted.
REVOKE DELETE, TRUNCATE ON preliminary_packages FROM rgb_app;
