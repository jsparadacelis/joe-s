# RGB-49 · Arreglos tras la revisión del Tester (Notion)

Rama: `fix/RGB-49-review` (desde `origin/main`). Solo front; sin cambios en `backend/`.

## Hallazgo 1 (bug, baja): «Equipo» en proyectos de ejemplo

En `PRY-EJ-00N` la pestaña muestra «No existe ese proyecto.» con un «Reintentar» inútil (`GET /api/projects/PRY-EJ-001/members` → 404). Los proyectos de ejemplo solo viven en el front.

- `frontend/app/projects/[code]/team/page.tsx`: si `isSampleProject(project.code)`, muestra el aviso «Proyecto de ejemplo: el equipo solo se gestiona en proyectos reales.» y no monta `ProjectTeamEditor` (mismo patrón que `scoring`).
- Test rojo primero: `frontend/__tests__/app/project-team.test.tsx` con `PRY-EJ-001`: aparece el aviso, no hay editor y no se pide el equipo (`/members`).

## Hallazgo 2 (hueco, baja): controles que el servidor va a rechazar

Una persona arquitecta sin función en el proyecto ve el formulario «Asignar» y los botones «Quitar»; la API responde 403 `no_authority`.

Regla del servidor (`backend/app/access/domain/policy.py`, `manage_project_members.py`): puede gestionar el equipo quien es socio o director del estudio, o tiene la función `project_director` en ese proyecto. Las funciones de firma (`licensed_signatory`, `site_management`, `sponsor`) solo las da o quita un socio o director.

Quién soy: `/api/me` solo da `{role, qualifications}`, no el id de la persona. El front cruza el correo de la sesión (Supabase, como `AccountMenu`) con `GET /api/members` para sacar el `member_id`, y busca en el equipo una asignación `project_director` con ese id. En `AUTH_MODE=dev` no hay sesión: decide solo el rol de `/api/me`.

- `frontend/lib/project-team.ts`: `type Viewer = { role: string; email: string | null }`, `canManageTeam(viewer, team, members)` y `canManageSigning(viewer)`; `fetchViewer()` por defecto (rol de `fetchMe`, correo de la sesión en modo supabase).
- `frontend/components/project/ProjectTeamEditor.tsx`: prop nueva `viewerFetcher`. Sin permiso: ni formulario ni columna/botones «Quitar», y una nota «Solo un socio, un director o el director de este proyecto puede cambiar el equipo.». Con permiso de director de proyecto (no socio/director): sin funciones de firma en el desplegable y sin «Quitar» en filas de firma. Si `/api/me` falla, se oculta (el servidor sigue decidiendo).
- Test rojo primero: `ProjectTeamEditor` con rol `architect` y sin función `project_director` no muestra «Asignar» ni «Quitar»; sí los muestra con `partner`, `director` o con la función `project_director` en el proyecto.
- Los tests existentes del editor pasan un `viewerFetcher` de socio: el requisito cambia, no se debilitan.

## Archivos

`frontend/app/projects/[code]/team/page.tsx`, `frontend/components/project/ProjectTeamEditor.tsx`, `frontend/lib/project-team.ts`, `frontend/__tests__/app/project-team.test.tsx` (nuevo), `frontend/__tests__/components/project/ProjectTeamEditor.test.tsx`, `frontend/__tests__/lib/project-team.test.ts`, este plan, `implementation_log.md` y pantallazos nuevos en `screenshots/`.

## Flujo

Escritor de tests (rojo) → Desarrollador (verde) → Tester (build real en el puerto 3049; API local en 8049 con la base `rgb_rgb49`; claro y oscuro; datos ficticios) → Juez (Opus) → PR sin mergear.
