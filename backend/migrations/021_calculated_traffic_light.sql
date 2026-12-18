-- RGB-11 (slice C): the traffic light is calculated by the server from the active weeks of the
-- current phase, never stored. The CHECK `active_requires_data` stops asking for it (relaxing a
-- constraint cannot invalidate existing rows). The column stays, unused, so nothing is lost.

ALTER TABLE projects DROP CONSTRAINT active_requires_data;
ALTER TABLE projects ADD CONSTRAINT active_requires_data CHECK (
    NOT active OR (
        current_phase > 0
        AND btrim(coalesce(responsible_id, '')) <> ''
        AND btrim(coalesce(next_milestone, '')) <> ''
    )
);

COMMENT ON COLUMN projects.traffic_light IS
    'Unused since RGB-11 slice C: the traffic light is calculated from the clock of the current phase.';
