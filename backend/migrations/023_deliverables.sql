-- RGB-36: the project's deliverables (working documents: memory, plans, reports) with the
-- PRD documentary lifecycle: draft -> in review -> approved -> issued -> corrected -> final,
-- and draft / in review / approved / final -> archived. The issued version is immutable: it is
-- copied to `deliverable_versions`, and correcting opens version n+1 from that data.
CREATE TABLE deliverables (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id uuid NOT NULL REFERENCES studies (id),
    project_id uuid NOT NULL,
    name text NOT NULL CHECK (btrim(name) <> ''),
    phase smallint NOT NULL REFERENCES phase_config (id),
    status text NOT NULL CHECK (
        status IN (
            'draft', 'in_review', 'approved', 'issued', 'corrected', 'final', 'archived'
        )
    ),
    version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
    author text NOT NULL CHECK (btrim(author) <> ''),
    reviewer text,
    approver text,
    signatory text,
    issued_at timestamptz,
    -- Only the official folder: no file uploads, no other protocols.
    folder_link text NOT NULL CHECK (folder_link ~* '^https?://[^[:space:]]+$'),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    -- An issued document always says who signed it and when.
    CONSTRAINT issued_requires_signature CHECK (
        status <> 'issued'
        OR (
            issued_at IS NOT NULL
            AND btrim(coalesce(signatory, '')) <> ''
        )
    ),
    -- The document belongs to a project of the same study: no row can cross studies.
    FOREIGN KEY (study_id, project_id) REFERENCES projects (study_id, id)
);

CREATE INDEX deliverables_by_project ON deliverables (project_id, created_at, id);

SELECT protect_study_table('deliverables');

-- The live document is updated in place (each change is audited), never deleted.
REVOKE DELETE, TRUNCATE ON deliverables FROM rgb_app;

-- Immutable copy of each issued version. It is never rewritten: a correction opens version n+1
-- on the live row from this data.
CREATE TABLE deliverable_versions (
    study_id uuid NOT NULL REFERENCES studies (id),
    deliverable_id uuid NOT NULL REFERENCES deliverables (id),
    project_id uuid NOT NULL,
    version integer NOT NULL CHECK (version >= 1),
    name text NOT NULL CHECK (btrim(name) <> ''),
    phase smallint NOT NULL REFERENCES phase_config (id),
    status text NOT NULL,
    author text NOT NULL CHECK (btrim(author) <> ''),
    reviewer text,
    approver text,
    signatory text,
    issued_at timestamptz,
    folder_link text NOT NULL,
    frozen_by text NOT NULL CHECK (btrim(frozen_by) <> ''),
    frozen_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (deliverable_id, version),
    FOREIGN KEY (study_id, project_id) REFERENCES projects (study_id, id)
);

SELECT protect_study_table('deliverable_versions');

-- Insert-only histories: not even the API may rewrite or remove a stored version.
REVOKE UPDATE, DELETE, TRUNCATE ON deliverable_versions FROM rgb_app;

CREATE TRIGGER deliverable_versions_immutable
    BEFORE UPDATE OR DELETE OR TRUNCATE ON deliverable_versions
    FOR EACH STATEMENT EXECUTE FUNCTION reject_alteration();
