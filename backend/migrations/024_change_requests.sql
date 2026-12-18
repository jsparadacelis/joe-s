-- RGB-38: the change log of a project. Each change request says what is to change and why, its
-- impact on the five PRD areas, the options studied, the recommendation, the promoter's decision
-- and the documents it affects. Lifecycle: proposed -> analyzed -> approved or rejected;
-- approved -> implemented. `version` counts state changes (1 on creation) for the audit trail.
CREATE TABLE change_requests (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id uuid NOT NULL REFERENCES studies (id),
    project_id uuid NOT NULL,
    origin text NOT NULL CHECK (btrim(origin) <> ''),
    cause text NOT NULL CHECK (btrim(cause) <> ''),
    description text NOT NULL CHECK (btrim(description) <> ''),
    -- Impact by area: a flag and its description, required when the area is marked.
    impact_scope boolean NOT NULL,
    impact_scope_description text NOT NULL DEFAULT '',
    impact_design boolean NOT NULL,
    impact_design_description text NOT NULL DEFAULT '',
    impact_regulation boolean NOT NULL,
    impact_regulation_description text NOT NULL DEFAULT '',
    impact_schedule boolean NOT NULL,
    impact_schedule_description text NOT NULL DEFAULT '',
    impact_documentation boolean NOT NULL,
    impact_documentation_description text NOT NULL DEFAULT '',
    -- Ordered lists of texts: the options studied and the affected documents (http/https links
    -- or ids of deliverables of the project, checked by the application).
    options jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(options) = 'array'),
    recommendation text NOT NULL CHECK (btrim(recommendation) <> ''),
    decision text NOT NULL DEFAULT '',
    affected_documents jsonb NOT NULL DEFAULT '[]'::jsonb
        CHECK (jsonb_typeof(affected_documents) = 'array'),
    status text NOT NULL CHECK (
        status IN ('proposed', 'analyzed', 'approved', 'rejected', 'implemented')
    ),
    version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
    decision_date date CHECK (decision_date BETWEEN '2000-01-01' AND '2100-12-31'),
    decision_medium text CHECK (decision_medium IN ('email', 'meeting', 'signature', 'other')),
    -- Who recorded the decision: set by the server from the request, never by the client.
    decided_by text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT marked_impact_has_description CHECK (
        (NOT impact_scope OR btrim(impact_scope_description) <> '')
        AND (NOT impact_design OR btrim(impact_design_description) <> '')
        AND (NOT impact_regulation OR btrim(impact_regulation_description) <> '')
        AND (NOT impact_schedule OR btrim(impact_schedule_description) <> '')
        AND (NOT impact_documentation OR btrim(impact_documentation_description) <> '')
    ),
    -- A decided change always says when, how and who; an undecided one has no decision yet.
    CONSTRAINT decision_complete CHECK (
        CASE
            WHEN status IN ('approved', 'rejected', 'implemented') THEN
                decision_date IS NOT NULL
                AND decision_medium IS NOT NULL
                AND btrim(coalesce(decided_by, '')) <> ''
            ELSE
                decision_date IS NULL AND decision_medium IS NULL AND decided_by IS NULL
        END
    ),
    -- The change belongs to a project of the same study: no row can cross studies.
    FOREIGN KEY (study_id, project_id) REFERENCES projects (study_id, id)
);

CREATE INDEX change_requests_by_project ON change_requests (project_id, created_at, id);

SELECT protect_study_table('change_requests');

-- The change is updated in place (each change is audited), never deleted.
REVOKE DELETE, TRUNCATE ON change_requests FROM rgb_app;
