# RGB-11 · Slice B · Próximo hito como dato del proyecto

Parte de RGB-11 (Cartera del estudio). La cartera muestra «Próximo hito» y cuenta «Hitos en 7 días», pero hoy la fecha llega siempre `null`: el hito vive como texto en `projects.next_milestone` (sin fecha) y, por otro lado, como dos campos MANUALES del bloque «Tiempo» de la ficha (fase 1). Esta slice convierte el hito (nombre + fecha) en un dato del proyecto con un único camino de edición. La slice A (exclusión de «No perseguir», bloqueo, días sin actualizar) va en paralelo: aquí solo se toca la cartera para la fecha del hito.

## Decisiones

1. **Almacenamiento canónico:** `projects.next_milestone` (existe) + nueva columna `projects.next_milestone_on date` (migración `020_next_milestone_on.sql`).
   - La migración rellena, para los proyectos sin hito en la columna, nombre y fecha desde la ficha de fase 1 (`exit_deliverables.content`), y la fecha cuando el nombre de la columna coincide con el de la ficha. No toca `updated_at` (no es una actualización hecha por una persona) ni las versiones congeladas.
2. **Caso de uso + ruta** (contexto `lifecycle`):
   - `GET /api/projects/{code}/next-milestone` → `{name, due_on, can_edit}` (lectura del recurso con el permiso calculado en el servidor). Se elige una lectura propia del recurso en vez de ampliar `GET /api/projects/{code}`: esa lectura es del contexto `portfolio`, que está cambiando la slice A, y calcular el permiso allí exigiría leer las funciones del proyecto en la transacción autenticada de RGB-55. Así el cambio queda autocontenido y sin conflictos.
   - `PUT /api/projects/{code}/next-milestone` con `{"name": str, "due_on": "AAAA-MM-DD"}`.
   - Permiso nuevo `edit_next_milestone` en `access.domain.policy`: socio, director o la persona con la función «Director de proyecto» en ese proyecto. Un actor de IA nunca (solo lee). En `AUTH_MODE=dev` las funciones salen del rol, como en el resto.
   - Validación (422, en español, con `field`): nombre obligatorio (recortado, máx. 200 caracteres, sin caracteres no almacenables); fecha obligatoria y válida (`AAAA-MM-DD`). **Una fecha pasada se admite**: el hito simplemente está vencido y la cartera no lo cuenta en «Hitos en 7 días».
   - Cualquier fase y también en pausa: el hito es un dato de seguimiento, no un cambio de estado.
   - Auditoría: `entity=project`, `action=set_next_milestone`, valores anterior y nuevo (`{name, due_on}`). Los rechazos (permiso y validación) también se auditan con `outcome=rejected`, como en la promoción. 403 `no_authority` (con `allowed`), 404 `project_not_found`.
   - Al guardar se actualiza `projects.updated_at`.
3. **Ficha:** «Próximo hito» y «Fecha del próximo hito» pasan de MANUAL a AUTO: se rellenan desde las columnas del proyecto, siguen siendo obligatorios para el 100 % (también en «Por promover», que usa la misma regla) y dejan de poder editarse por `PUT /sheet` (campo desconocido). La versión 1 congelada al promover guarda los valores que tenía (no se reconstruye). El bloque «Tiempo» indica que el hito se edita en «Plan y tiempos».
4. **Cartera:** `GET /api/portfolio` devuelve `next_milestone: {name, date}` con `date = next_milestone_on`. El front ya cuenta «Hitos en 7 días» como fechas entre hoy y hoy+7 inclusive (verificado con sus tests).
5. **Front:** editor en la pestaña «Plan y tiempos» (`NextMilestoneEditor`), para proyectos reales: muestra hito y fecha; «Editar próximo hito» → formulario (Nombre, Fecha) → Guardar / Cancelar; errores por campo en español (`role="alert"`), foco al primer campo con error y de vuelta al botón al cerrar; deshabilitado con el motivo visible si no hay permiso. Claro y oscuro.
6. `activation_gaps` y el CHECK `active_requires_data` no cambian (siguen pidiendo el nombre del hito).

## Archivos

Back:
- `backend/migrations/020_next_milestone_on.sql`
- `backend/app/access/domain/actions.py`, `policy.py` (permiso)
- `backend/app/lifecycle/domain/next_milestone.py` (valor y validación), `errors.py`, `project.py` (`next_milestone_on`), `ports.py`
- `backend/app/lifecycle/application/next_milestone_service.py`
- `backend/app/lifecycle/infrastructure/postgres_lifecycle.py`
- `backend/app/api/next_milestone_routes.py`, `dependencies.py`, `main.py`
- `backend/app/opportunity/domain/project_sheet.py`, `infrastructure/postgres_project_sheets.py`, `backend/app/to_promote/infrastructure/postgres_candidates.py`
- `backend/app/portfolio/domain/project.py`, `application/queries.py`, `infrastructure/postgres_projects.py`, `backend/app/api/opportunity_routes.py`
- `backend/app/shared/seed_demo.py` (la semilla escribe la fecha en la columna)
- Tests en `backend/tests/**` de cada capa.

Front:
- `frontend/lib/next-milestone.ts`, `frontend/components/timing/NextMilestoneEditor.tsx`, `frontend/app/projects/[code]/plan-and-timing/page.tsx`
- `frontend/lib/sheet.ts` (los dos campos dejan de ser editables), `frontend/components/project/sheet/SheetBlock.tsx` (aviso en «Tiempo»)
- Tests en `frontend/__tests__/**`.

## Pruebas

TDD: dominio (validación, política), caso de uso con `create_autospec`, adaptador y migración contra Postgres real (con RLS), contrato de rutas, Jest del front. Pantallazos en `screenshots/slice-b-*-{claro,oscuro}.png`.
