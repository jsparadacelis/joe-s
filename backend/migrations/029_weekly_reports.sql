-- RGB-42: weekly report drafted by Claude, and the record of every run of an AI agent.
-- A run is inserted before the model is called and closed once, with its output or with why it
-- failed; after that nobody rewrites it. The input holds project codes and figures, never names,
-- people or free text. A report belongs to a week (its Monday) and is replaced only while it is
-- a draft.

CREATE TABLE ai_runs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id uuid NOT NULL REFERENCES studies (id),
    agent text NOT NULL CHECK (btrim(agent) <> ''),
    week_start date NOT NULL CHECK (extract(isodow FROM week_start) = 1),
    instructions_version text NOT NULL CHECK (btrim(instructions_version) <> ''),
    requested_model text NOT NULL CHECK (btrim(requested_model) <> ''),
    -- The model that really answered: a refusal may be served by another one.
    model text,
    input jsonb NOT NULL,
    -- As received, even when it was not valid JSON.
    output text,
    outcome text NOT NULL DEFAULT 'running' CHECK (outcome IN ('running', 'ok', 'failed')),
    failure_reason text,
    failure_detail text CHECK (char_length(failure_detail) <= 1000),
    input_tokens integer CHECK (input_tokens >= 0),
    output_tokens integer CHECK (output_tokens >= 0),
    started_by text NOT NULL CHECK (btrim(started_by) <> ''),
    started_at timestamptz NOT NULL,
    finished_at timestamptz,
    UNIQUE (study_id, id),
    CONSTRAINT finished_unless_running CHECK ((outcome = 'running') = (finished_at IS NULL)),
    CONSTRAINT only_a_failure_has_a_reason CHECK (
        (outcome = 'failed') = (failure_reason IS NOT NULL)
    )
);

CREATE INDEX ai_runs_by_study ON ai_runs (study_id, started_at, id);

-- Two simultaneous requests never pay for two drafts of the same week.
CREATE UNIQUE INDEX ai_runs_one_running_per_week ON ai_runs (study_id, agent, week_start)
    WHERE outcome = 'running';

SELECT protect_study_table('ai_runs');

-- The API may only close a run: what was sent, by whom and when is written once.
REVOKE UPDATE, DELETE, TRUNCATE ON ai_runs FROM rgb_app;
GRANT UPDATE (
    model, output, outcome, failure_reason, failure_detail, input_tokens, output_tokens,
    finished_at
) ON ai_runs TO rgb_app;

CREATE FUNCTION reject_finished_run_alteration() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.outcome <> 'running' THEN
        RAISE EXCEPTION 'a finished AI run is immutable';
    END IF;
    RETURN NEW;
END
$$;

REVOKE EXECUTE ON FUNCTION reject_finished_run_alteration() FROM PUBLIC;

CREATE TRIGGER ai_runs_finished_immutable
    BEFORE UPDATE ON ai_runs
    FOR EACH ROW EXECUTE FUNCTION reject_finished_run_alteration();

CREATE TRIGGER ai_runs_never_deleted
    BEFORE DELETE OR TRUNCATE ON ai_runs
    FOR EACH STATEMENT EXECUTE FUNCTION reject_alteration();

CREATE TABLE weekly_reports (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id uuid NOT NULL REFERENCES studies (id),
    week_start date NOT NULL CHECK (extract(isodow FROM week_start) = 1),
    -- 'reviewed' is set by a person (RGB-43); no AI path leaves the draft state.
    status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'reviewed')),
    content jsonb NOT NULL,
    run_id uuid NOT NULL,
    version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
    generated_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (study_id, week_start),
    UNIQUE (study_id, id),
    FOREIGN KEY (study_id, run_id) REFERENCES ai_runs (study_id, id)
);

SELECT protect_study_table('weekly_reports');

REVOKE DELETE, TRUNCATE ON weekly_reports FROM rgb_app;
