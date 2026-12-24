-- RGB-40: task board by phase and weekly commitments.
-- A project configures a WIP limit (only a warning when exceeded). Each task belongs to a phase
-- of its project and is born todo; its calendar completion day (`completed_on`) feeds the weekly
-- commitments: at most one per task and week, identified by the Monday (`week_start`). A
-- commitment is withdrawn before Friday (kept as a row, never deleted) and from Friday on an
-- active unfulfilled one accepts the reason it was missed.

ALTER TABLE projects
    ADD COLUMN wip_limit integer NOT NULL DEFAULT 4 CHECK (wip_limit BETWEEN 1 AND 20);

CREATE TABLE project_tasks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id uuid NOT NULL REFERENCES studies (id),
    project_id uuid NOT NULL,
    phase integer NOT NULL CHECK (phase BETWEEN 0 AND 7),
    title text NOT NULL CHECK (btrim(title) <> '' AND char_length(title) <= 300),
    assignee_id uuid,
    status text NOT NULL CHECK (status IN ('todo', 'in_progress', 'done', 'discarded')),
    discard_reason text CHECK (char_length(discard_reason) <= 1000),
    completed_on date,
    created_by text NOT NULL CHECK (btrim(created_by) <> '' AND char_length(created_by) <= 200),
    version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (study_id, id),
    UNIQUE (study_id, project_id, id),
    -- A discarded task keeps why it was discarded; no other state carries a reason.
    CONSTRAINT discarded_has_reason CHECK (
        status <> 'discarded' OR btrim(coalesce(discard_reason, '')) <> ''
    ),
    CONSTRAINT only_discarded_has_reason CHECK (
        status = 'discarded' OR discard_reason IS NULL
    ),
    -- Only a done task records the calendar day it was completed.
    CONSTRAINT done_has_completion_date CHECK (
        (status = 'done' AND completed_on IS NOT NULL)
        OR (status <> 'done' AND completed_on IS NULL)
    ),
    FOREIGN KEY (study_id, project_id) REFERENCES projects (study_id, id),
    FOREIGN KEY (study_id, assignee_id) REFERENCES study_members (study_id, id)
);

CREATE INDEX project_tasks_by_project ON project_tasks (project_id, created_at, id);

SELECT protect_study_table('project_tasks');

-- Tasks are updated in place (each change is audited), never deleted.
REVOKE DELETE, TRUNCATE ON project_tasks FROM rgb_app;

CREATE TABLE task_commitments (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id uuid NOT NULL REFERENCES studies (id),
    project_id uuid NOT NULL,
    task_id uuid NOT NULL,
    week_start date NOT NULL CHECK (extract(isodow FROM week_start) = 1),
    committed_by text NOT NULL CHECK (
        btrim(committed_by) <> '' AND char_length(committed_by) <= 200
    ),
    committed_at timestamptz NOT NULL DEFAULT now(),
    withdrawn_at timestamptz,
    miss_cause text CHECK (
        miss_cause IS NULL
        OR (btrim(miss_cause) <> '' AND char_length(miss_cause) <= 1000)
    ),
    cause_recorded_by text CHECK (
        cause_recorded_by IS NULL
        OR (btrim(cause_recorded_by) <> '' AND char_length(cause_recorded_by) <= 200)
    ),
    cause_recorded_at timestamptz,
    version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (task_id, week_start),
    UNIQUE (study_id, id),
    -- The miss cause, who recorded it and when travel together.
    CONSTRAINT cause_fields_together CHECK (
        (miss_cause IS NULL) = (cause_recorded_by IS NULL)
        AND (miss_cause IS NULL) = (cause_recorded_at IS NULL)
    ),
    FOREIGN KEY (study_id, project_id) REFERENCES projects (study_id, id),
    FOREIGN KEY (study_id, project_id, task_id)
        REFERENCES project_tasks (study_id, project_id, id)
);

CREATE INDEX task_commitments_by_project ON task_commitments (project_id, created_at, id);

SELECT protect_study_table('task_commitments');

-- Commitments are withdrawn or recommitted in place, never deleted.
REVOKE DELETE, TRUNCATE ON task_commitments FROM rgb_app;
