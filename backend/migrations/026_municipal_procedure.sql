-- RGB-37: internal milestones of the municipal procedure in phase 4 (project basic): the
-- presentation, the authority's requirements with their deadline/tasks and correction
-- deliverable linked to the issued version, the correction and the granted license with its
-- conditions. It is not a project state: no AI action changes it, and the authority wait is
-- an `authority_wait` pause of the timing context.
--
-- The issued deliverable version stays immutable in `deliverable_versions`; correcting opens
-- version n+1 on the live `deliverables` row.

-- The composite foreign keys from requirements point at a deliverable of the same study.
ALTER TABLE deliverables
    ADD CONSTRAINT deliverables_study_id_id_key UNIQUE (study_id, id);

CREATE TABLE municipal_procedures (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id uuid NOT NULL REFERENCES studies (id),
    project_id uuid NOT NULL,
    status text NOT NULL CHECK (
        status IN ('presented', 'requirement', 'corrected', 'granted')
    ),
    presented_on date NOT NULL,
    granted_on date,
    license_conditions jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (
        jsonb_typeof(license_conditions) = 'array'
    ),
    version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id),
    UNIQUE (study_id, id),
    UNIQUE (study_id, project_id, id),
    -- A granted license always has its date and at least one condition.
    CONSTRAINT granted_license_has_date_and_conditions CHECK (
        status <> 'granted'
        OR (
            granted_on IS NOT NULL
            AND jsonb_array_length(license_conditions) > 0
        )
    ),
    -- Only a granted procedure carries a license date and conditions.
    CONSTRAINT ungranted_has_no_license CHECK (
        status = 'granted'
        OR (granted_on IS NULL AND license_conditions = '[]'::jsonb)
    ),
    CONSTRAINT granted_not_before_presented CHECK (
        granted_on IS NULL OR granted_on >= presented_on
    ),
    FOREIGN KEY (study_id, project_id) REFERENCES projects (study_id, id)
);

SELECT protect_study_table('municipal_procedures');

-- Updated in place (each change is audited), never deleted.
REVOKE DELETE, TRUNCATE ON municipal_procedures FROM rgb_app;

CREATE TABLE municipal_requirements (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id uuid NOT NULL REFERENCES studies (id),
    project_id uuid NOT NULL,
    procedure_id uuid NOT NULL,
    position integer NOT NULL CHECK (position >= 1),
    description text NOT NULL CHECK (
        btrim(description) <> '' AND char_length(description) <= 2000
    ),
    received_on date NOT NULL,
    due_on date NOT NULL CHECK (due_on >= received_on),
    status text NOT NULL CHECK (status IN ('open', 'corrected')),
    completed_on date,
    issued_deliverable_id uuid NOT NULL,
    issued_version integer NOT NULL CHECK (issued_version >= 1),
    correction_deliverable_id uuid NOT NULL,
    correction_version integer NOT NULL CHECK (correction_version >= 2),
    version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (study_id, id),
    CONSTRAINT correction_has_completion_date CHECK (
        (status = 'open' AND completed_on IS NULL)
        OR (status = 'corrected' AND completed_on IS NOT NULL)
    ),
    CONSTRAINT completed_not_before_received CHECK (
        completed_on IS NULL OR completed_on >= received_on
    ),
    -- The correction opens version n+1 of the same issued deliverable.
    CONSTRAINT correction_follows_issued_version CHECK (
        correction_version = issued_version + 1
    ),
    FOREIGN KEY (study_id, project_id, procedure_id)
        REFERENCES municipal_procedures (study_id, project_id, id),
    FOREIGN KEY (study_id, project_id) REFERENCES projects (study_id, id),
    FOREIGN KEY (study_id, issued_deliverable_id) REFERENCES deliverables (study_id, id),
    FOREIGN KEY (study_id, correction_deliverable_id) REFERENCES deliverables (study_id, id)
);

CREATE INDEX municipal_requirements_by_procedure
    ON municipal_requirements (procedure_id, position, created_at, id);

SELECT protect_study_table('municipal_requirements');

REVOKE DELETE, TRUNCATE ON municipal_requirements FROM rgb_app;

CREATE TABLE municipal_requirement_tasks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id uuid NOT NULL REFERENCES studies (id),
    requirement_id uuid NOT NULL,
    position integer NOT NULL CHECK (position >= 1),
    description text NOT NULL CHECK (
        btrim(description) <> '' AND char_length(description) <= 500
    ),
    done boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (study_id, requirement_id) REFERENCES municipal_requirements (study_id, id)
);

CREATE INDEX municipal_requirement_tasks_by_requirement
    ON municipal_requirement_tasks (requirement_id, position, created_at, id);

SELECT protect_study_table('municipal_requirement_tasks');

REVOKE DELETE, TRUNCATE ON municipal_requirement_tasks FROM rgb_app;
