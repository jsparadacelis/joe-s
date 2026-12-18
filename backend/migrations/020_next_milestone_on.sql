-- RGB-11 (slice B): the next milestone is project data with a due date. `projects.next_milestone`
-- (name) already exists; this adds its date. The project sheet stops storing them as manual
-- fields and reads them from these columns; activation (`active_requires_data`) still needs
-- only the name.

ALTER TABLE projects ADD COLUMN IF NOT EXISTS next_milestone_on date;

-- Bring over what the phase 1 sheets already hold (dates there were validated as YYYY-MM-DD).
-- A project without a milestone takes name and date from its sheet; one whose milestone has the
-- same name takes the date. `updated_at` is left alone: no person changed anything, and frozen
-- versions are never touched.
UPDATE projects p
SET next_milestone = btrim(d.content ->> 'next_milestone'),
    next_milestone_on = CASE
        WHEN d.content ->> 'next_milestone_on' ~ '^\d{4}-\d{2}-\d{2}$'
            THEN (d.content ->> 'next_milestone_on')::date
    END
FROM exit_deliverables d
WHERE d.project_id = p.id
    AND d.phase = 1
    AND btrim(coalesce(p.next_milestone, '')) = ''
    AND btrim(coalesce(d.content ->> 'next_milestone', '')) <> '';

UPDATE projects p
SET next_milestone_on = (d.content ->> 'next_milestone_on')::date
FROM exit_deliverables d
WHERE d.project_id = p.id
    AND d.phase = 1
    AND p.next_milestone_on IS NULL
    AND btrim(p.next_milestone) = btrim(d.content ->> 'next_milestone')
    AND d.content ->> 'next_milestone_on' ~ '^\d{4}-\d{2}-\d{2}$';
