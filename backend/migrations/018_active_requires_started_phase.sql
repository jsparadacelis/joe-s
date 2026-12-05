-- RGB-8 review: «active» always means a started project. Phase 0 is an opportunity (including one
-- the study decided not to pursue), so it can never be active. This is the database counterpart of
-- `activation_gaps`, the single rule shared by the lifecycle and the portfolio.

-- Refuse to apply if the new rule would break existing rows: the migration does not guess how to
-- fix them.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM projects WHERE active AND current_phase = 0) THEN
        RAISE EXCEPTION 'Hay proyectos activos en fase 0; desactívalos o promuévelos antes de aplicar esta migración';
    END IF;
END
$$;

ALTER TABLE projects DROP CONSTRAINT active_requires_data;
ALTER TABLE projects ADD CONSTRAINT active_requires_data CHECK (
    NOT active OR (
        current_phase > 0
        AND btrim(coalesce(responsible_id, '')) <> ''
        AND btrim(coalesce(next_milestone, '')) <> ''
        AND traffic_light IS NOT NULL
    )
);
