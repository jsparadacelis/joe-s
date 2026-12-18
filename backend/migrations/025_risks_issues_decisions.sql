-- RGB-39: the project's register of risks and issues, and its register of approved decisions.
-- A risk has not happened yet; an issue already has. When a risk occurs it is closed and a new
-- issue, linked to it, is opened. A cross-data alert may propose a risk, which waits for a
-- person to accept or dismiss it. Decisions are immutable: one is annulled only by recording
-- another that supersedes it.

-- The owner of a risk is referenced together with its study, so no row can cross studies
-- (`study_members (study_id, id)` is already unique since 011_project_members).

CREATE TABLE risks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id uuid NOT NULL REFERENCES studies (id),
    project_id uuid NOT NULL,
    kind text NOT NULL CHECK (kind IN ('risk', 'issue')),
    status text NOT NULL CHECK (status IN ('proposed', 'open', 'closed', 'dismissed')),
    description text NOT NULL CHECK (
        btrim(description) <> '' AND char_length(description) <= 2000
    ),
    impact text NOT NULL CHECK (impact IN ('low', 'medium', 'high')),
    owner_id uuid,
    response text CHECK (char_length(response) <= 2000),
    review_on date,
    origin_alert text CHECK (btrim(origin_alert) <> ''),
    dismissal_reason text CHECK (char_length(dismissal_reason) <= 1000),
    from_risk_id uuid UNIQUE,
    version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (study_id, id),
    -- An issue has already happened: it is never a proposal nor dismissed.
    CONSTRAINT issue_is_open_or_closed CHECK (kind = 'risk' OR status IN ('open', 'closed')),
    -- Open and closed items always have someone responsible; a proposal may wait for one.
    CONSTRAINT open_or_closed_requires_owner CHECK (
        status NOT IN ('open', 'closed') OR owner_id IS NOT NULL
    ),
    CONSTRAINT dismissed_requires_reason CHECK (
        status <> 'dismissed' OR btrim(coalesce(dismissal_reason, '')) <> ''
    ),
    -- Only an issue comes from a risk that occurred (and each risk occurs once: UNIQUE).
    CONSTRAINT only_an_issue_comes_from_a_risk CHECK (from_risk_id IS NULL OR kind = 'issue'),
    FOREIGN KEY (study_id, project_id) REFERENCES projects (study_id, id),
    FOREIGN KEY (study_id, owner_id) REFERENCES study_members (study_id, id),
    FOREIGN KEY (study_id, from_risk_id) REFERENCES risks (study_id, id)
);

CREATE INDEX risks_by_project ON risks (project_id, created_at, id);

-- One alert proposes at most one pending risk per project; a dismissed or closed one may be
-- proposed again.
CREATE UNIQUE INDEX risks_one_pending_per_alert ON risks (project_id, origin_alert)
    WHERE origin_alert IS NOT NULL AND status IN ('proposed', 'open');

SELECT protect_study_table('risks');

-- Risks and issues are updated in place (each change is audited), never deleted.
REVOKE DELETE, TRUNCATE ON risks FROM rgb_app;

CREATE TABLE decisions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id uuid NOT NULL REFERENCES studies (id),
    project_id uuid NOT NULL,
    summary text NOT NULL CHECK (btrim(summary) <> '' AND char_length(summary) <= 2000),
    decided_by text NOT NULL CHECK (btrim(decided_by) <> '' AND char_length(decided_by) <= 200),
    decided_on date NOT NULL,
    recorded_by text NOT NULL CHECK (btrim(recorded_by) <> ''),
    -- Each decision is superseded at most once, and only by one of the same study.
    supersedes uuid UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (study_id, id),
    CONSTRAINT a_decision_does_not_supersede_itself CHECK (supersedes <> id),
    FOREIGN KEY (study_id, project_id) REFERENCES projects (study_id, id),
    FOREIGN KEY (study_id, supersedes) REFERENCES decisions (study_id, id)
);

CREATE INDEX decisions_by_project ON decisions (project_id, decided_on, created_at, id);

SELECT protect_study_table('decisions');

-- Insert-only: not even the API may rewrite or remove a decision, nor the owner (trigger).
REVOKE UPDATE, DELETE, TRUNCATE ON decisions FROM rgb_app;

CREATE TRIGGER decisions_immutable
    BEFORE UPDATE OR DELETE OR TRUNCATE ON decisions
    FOR EACH STATEMENT EXECUTE FUNCTION reject_alteration();
