# RGB-36 · Registro de implementación

Rama `rgb-36/document-deliverables`. Tarea **backend** de «Entregables con estados documentales y permisos»: el
contexto `deliverables` con el ciclo documental del PRD (borrador → en revisión → aprobado → emitido → subsanado →
final o archivado), las dos acciones documentales de la política, la copia inmutable de cada versión emitida, la
auditoría de cada transición y rechazo, y las rutas bajo `/api/projects/{code}/deliverables`. El front va en otro PR.

Los tests en rojo se escribieron antes de implementar (commit `c4a9608`); este registro empieza con el Desarrollador.

## Escritor de tests

- `backend/tests/deliverables/domain/test_deliverable.py`: las siete transiciones del PRD y las que no lo son
  (`invalid_transition`), los permisos por transición, `Deliverable.create` (v1 en borrador), `edit()` bloqueado en
  emitido/final/archivado, la emisión (firmante y fecha) y la corrección (versión n+1 que limpia la firma), y el enlace
  solo `http`/`https` (más `ftp`, `javascript` y texto suelto).
- `backend/tests/deliverables/application/{support.py,test_use_cases.py}`: los cuatro casos de uso con puertos
  simulados (`create_autospec`): crear/editar/listar/transicionar, permisos por función del proyecto, auditoría de cada
  éxito y de cada rechazo (permiso, transición inválida, bloqueado), proyecto o entregable desconocido, y las
  `permissions` (incluidas `can_edit` y `actions`) que se devuelven.
- `backend/tests/access/domain/test_policy.py` (`TestDocumentActions`): `APPROVE_DOCUMENT` solo para el líder técnico
  del proyecto y `ISSUE_DOCUMENT` solo para el firmante habilitado, en las ocho fases; socio y director **no** pueden
  suplirlos; ninguna otra función del proyecto los tiene; un rechazo devuelve quién puede; la IA tampoco.
- `backend/tests/deliverables/infrastructure/test_postgres_deliverables.py`: migración `023` con RLS forzada en las dos
  tablas, CHECKs (estado, versión, enlace, emitido con firmante y fecha, proyecto del mismo estudio), `rgb_app` no puede
  borrar entregables ni reescribir/borrar versiones, una versión por número, el adaptador (proyecto con `FOR UPDATE`,
  alta con id de la base, lectura por proyecto, guardado y versiones) y el aislamiento entre estudios A/B.
- `backend/tests/api/test_deliverable_routes.py`: las cuatro rutas con casos de uso simulados, forma de la respuesta,
  códigos de error (`project_not_found`, `deliverable_not_found`, `forbidden` con `allowed`, `invalid_transition`,
  `deliverable_locked`, `invalid_link`, `invalid_field`) y que solo existe `POST` bajo `/transitions`.
- `backend/tests/api/test_deliverable_routes_postgres.py`: el ciclo completo por HTTP contra Postgres real (crear,
  editar, enviar, aprobar, emitir con copia inmutable, bloqueo, subsanar, reemitir, finalizar y archivar), los permisos
  por rol de `AUTH_MODE=dev`, la auditoría de los rechazos, el aislamiento entre estudios y los 404/409/422.
- `backend/tests/test_architecture.py`: `deliverables` entre los contextos que piden permiso a la política; el dominio
  puro; el adaptador Postgres solo cableado en `api/dependencies.py`; ni `ai` ni `report` importan el contexto; solo
  `api/dependencies.py` y `api/deliverable_routes.py` tocan los casos de uso de escritura.

## Desarrollador

### Qué se hizo

**Base de datos** — `backend/migrations/023_deliverables.sql` (la 017 ya está ocupada por el endurecimiento de
auditoría):

- `deliverables`: una fila por documento con `study_id`, `project_id`, `name`, `phase`, `status` (CHECK con los siete
  estados), `version >= 1`, `author`, `reviewer`, `approver`, `signatory`, `issued_at`, `folder_link` (CHECK
  `^https?://[^[:space:]]+$`), `created_at`/`updated_at`. FK compuesta `(study_id, project_id)` a `projects`: ninguna
  fila cruza estudios. CHECK `issued_requires_signature` (emitido exige firmante y fecha).
- `deliverable_versions`: copia inmutable de cada versión emitida, PK `(deliverable_id, version)`, FK compuesta igual y
  `frozen_by`/`frozen_at`. `protect_study_table` (RLS forzada) en ambas; `REVOKE DELETE, TRUNCATE` en `deliverables` y
  `REVOKE UPDATE, DELETE, TRUNCATE` en `deliverable_versions`, más el disparador `reject_alteration()` (el de la 004)
  `BEFORE UPDATE OR DELETE OR TRUNCATE ... FOR EACH STATEMENT`.

**Dominio** — `backend/app/deliverables/domain/` (Python puro):

- `status.py`: `DocumentStatus` y `Transition`.
- `deliverable.py`: tabla `TRANSITIONS` (origen → destino y permiso), `allowed_transitions`, `required_permission`,
  `is_web_link`, `Deliverable.create` (v1 en borrador) y `edit`, `Deliverable.transition` (aprobar deja revisor y
  aprobador; emitir deja firmante y fecha; subsanar abre n+1 y limpia la firma) y `permissions_for` (`can_edit` y
  `actions` ordenadas). `edit()` en emitido/final/archivado lanza `DeliverableLocked`.
- `errors.py`: `project_not_found`, `deliverable_not_found`, `forbidden` (con `allowed`), `invalid_transition`,
  `deliverable_locked`, `invalid_field`/`invalid_link`, con mensajes en español.
- `ports.py`: `DeliverableRepository` y `DeliverableProject`.

**Aplicación** — `backend/app/deliverables/application/`:

- `authority.py` pregunta a la política central (`edition`, `approval`, `issuing`); `view.py` compone
  `DeliverableView(deliverable, permissions)`.
- `create_deliverable.py`, `edit_deliverable.py`, `transition_deliverable.py` y `list_deliverables.py`. Los tres de
  escritura bloquean proyecto y entregable (`FOR UPDATE`), calculan el permiso de cada acto, auditan éxito y rechazo
  (con `version` y `Outcome.REJECTED`) y solo elevan el proyecto/entregable desconocido. Al emitir, guardan primero la
  copia inmutable y después la fila viva.
- `access`: `Action.APPROVE_DOCUMENT` y `Action.ISSUE_DOCUMENT`; `policy.py` las resuelve por la función del
  proyecto (`TECHNICAL_LEAD`, `LICENSED_SIGNATORY`), sin suplencia de socio/director.

**Infraestructura y API**:

- `infrastructure/postgres_deliverables.py`: proyecto con `FOR UPDATE` opcional, listado por creación, alta con el id
  que asigna la base, guardado, copia de versión y versiones ordenadas; todo por la conexión de `study_transaction`
  (RLS).
- `api/deliverable_routes.py` (GET, POST, PATCH y `POST /{id}/transitions`), cuatro unidades de trabajo en
  `api/dependencies.py` y el router en `api/main.py`.

### Decisiones

- **Permisos documentales sin suplencias:** aprobar es solo del líder técnico del proyecto y emitir solo del firmante
  habilitado del proyecto. Ni socio ni director sustituyen; el resto de actos (crear, editar, enviar, devolver,
  subsanar, finalizar, archivar) van con `EDIT_PROJECT`, el mismo equipo que edita el paquete de RGB-35. Queda anotado
  en el plan como decisión a confirmar con RGB antes de desplegar.
- **Inmutabilidad:** la copia se escribe al emitir y la tabla no admite `UPDATE`/`DELETE`/`TRUNCATE` ni siquiera para
  `rgb_app`. «Subsanado» abre la versión n+1 en la fila viva con los datos de la emitida (mismo enlace y nombre) y
  limpia firma, aprobador, revisor y fecha; la emitida no se toca. Volver a emitir guarda la copia de la n+1.
- **Auditoría:** cada transición y cada rechazo (permiso, transición inválida, entregable bloqueado, enlace o campo
  inválido) escribe `deliverable`/acción/`ok|rejected` con la versión. El alta rechazada se audita con el código del
  proyecto porque todavía no hay id de entregable.
- **Errores:** se devuelven como resultado (`Resultado(error)`) dentro de la transacción para que la auditoría del
  rechazo se confirme; la ruta los traduce a 403/409/422. Proyecto y entregable desconocidos sí se elevan (404), porque
  no hay nada que auditar.
- **Enlace:** el dominio exige `http`/`https` con dominio y sin espacios; la base lo repite como CHECK. Cualquier otro
  esquema es 422 `invalid_link`.
- **`permissions` en la respuesta:** las calcula el servidor con la política real (`can_edit` y `actions`); el cliente
  nunca decide qué puede hacer.
- **Fase del entregable:** se toma de la fase actual del proyecto al crearlo; no se mueve al transicionar (el
  seguimiento del entregable de salida queda fuera de alcance).

### Tests corregidos (justificación)

- `backend/tests/deliverables/domain/test_deliverable.py`: la tabla esperada incluía `corrected → archived` y
  `archive` entre las acciones de una versión subsanada. El plan solo permite archivar desde borrador, en revisión,
  aprobado o final; subsanado solo vuelve a revisión. Se corrige la expectativa (no se debilita: sigue comprobando
  todas las transiciones y que las demás fallan).
- `backend/tests/deliverables/application/test_use_cases.py`: esperaba que el líder técnico viera solo `approve` y
  `can_edit = False`. La decisión de esta entrega da `EDIT_PROJECT` al líder técnico (equipo de RGB-35), así que ve las
  acciones de edición y `can_edit = True`. Se corrige la expectativa.
- `backend/tests/deliverables/infrastructure/test_postgres_deliverables.py`: el estado inválido se probaba pasando
  `status="published"` por el adaptador, que falla antes en Python (`DocumentStatus`); ahora se inserta por SQL para
  comprobar el CHECK de la base. El alta de versión se prueba con `issued_at` real porque el CHECK de emitido exige
  firmante y fecha.
- `backend/tests/api/test_deliverable_routes_postgres.py`: el rechazo de alta se probaba con un arquitecto con
  cualificación de firmante; el arquitecto **sí** edita (equipo de RGB-35), así que ahora se usa administración con esa
  cualificación. Se quita al líder técnico de la lista de «no aprueban» (es quien aprueba).
- `backend/app/deliverables/domain/errors.py`: el mensaje de transición inválida no contenía la palabra
  «transición»; se añade «esa transición no está permitida» para que el test de mensajes en español compruebe lo que
  dice el plan sin rebajar la aserción.

## Comprobaciones

Entorno: `DATABASE_URL=postgresql://rgb:rgb@localhost:54329/rgb` (Postgres 16 local, `rgb:rgb`; el contenedor
`staging-db-1` ya ocupaba el puerto y se usó tal cual, sin tocar `joe-s-db-1`), intérprete
`/home/sebastian/Projects/joe-s/.venv-back` (Python 3.10, FastAPI 0.162.0, ruff 0.17.7).

- `git fetch origin`: la rama está sobre `origin/main` (`08f63e9`, merge del PR #132); sin conflictos.
- `ruff check backend`: **All checks passed!**
- `ruff format --check backend`: **542 ficheros ya formateados**.
- Suites de la tarea (dominio, aplicación, infraestructura, rutas simuladas y con Postgres, política y arquitectura):
  **512 pasan, 0 fallan** (54 s). Incluye **222 tests nuevos** del contexto y sus rutas
  (`domain/test_deliverable.py` 107, `application/test_use_cases.py` 39,
  `infrastructure/test_postgres_deliverables.py` 29, rutas simuladas 22 y rutas con Postgres 25), más los de
  `TestDocumentActions` y los dos de arquitectura.
- `pytest backend` completo con Postgres real: **5046 pasan, 0 fallan, 0 omitidos** (18 min 37 s), 4 avisos
  preexistentes (2 de `starlette.testclient` y 2 de `pydantic` en tests de concurrencia ajenos). Incluye toda la
  integración con RLS, la inmutabilidad de las versiones, el ciclo documental por HTTP y el aislamiento A/B.
- Fallas de entorno conocidas: **ninguna en esta pasada**. El contenedor `joe-s-db-1` estaba parado y su puerto
  (54329) lo ocupaba `staging-db-1` con las mismas credenciales; se usó ese Postgres tal cual y no se tocó
  `joe-s-db-1` (sigue parado).

## Pendiente para el front (otro PR)

- Pestaña «Entregables» del proyecto, tabla con chip de estado, versión y enlace, panel de detalle con las acciones
  permitidas y confirmación al emitir. Consume estas rutas; el contrato ya incluye `permissions`.
- Confirmar con RGB las decisiones 4 y 5 del plan (permisos sin suplencias y número de migración) antes de desplegar.
- La migración `023` no se ha aplicado en Supabase ni se ha desplegado nada: queda para el despliegue.

## Front · Tester

Rama `rgb-36/deliverables-front`, implementación de los commits `8a7ed72`…`11bd142`. Build de producción real
(`npx next build --webpack` + `npx next start -p 3036`, sin tocar el 3000), sin backend: los `PRY-EJ-*` responden con la
API simulada de `lib/deliverables.ts`. Navegador: Chromium headless de Playwright (`playwright-core` + Chromium 1248),
1280 × 900 y 320 px, tema con `localStorage['rgb-theme']` (`data-theme` comprobado en cada pasada).

### Comandos y resultados

- `npm run lint`: **0 errores**, los 2 avisos preexistentes de `__tests__/lib/auth.test.ts` (`_omit`).
- `npm run typecheck`: limpio. **Falla de entorno conocida:** el `node_modules` compartido (enlace a
  `/home/sebastian/Projects/joe-s/frontend/node_modules`) no tiene `@playwright/test` (lo añadió el PR #132 de staging),
  así que `tsc` y el paso de tipos de `next build` fallan en `e2e/staging-smoke.spec.ts` y `playwright.config.ts`,
  ajenos a RGB-36. Se resolvió con un `node_modules/@playwright/test` temporal en la raíz del worktree (enlace al del
  worktree de staging, ignorado por git y borrado al terminar); con él, typecheck y build limpios.
- `npm test`: **164 suites, 3686 tests en verde** (3680 de la implementación + 6 nuevos del Tester).
- `npx next build --webpack`: compila; `ƒ /projects/[code]/deliverables` en la lista de rutas.
- Consola del navegador: solo lo preexistente del shell sin backend (`favicon.ico` 404 y `localhost:8000/api/me`,
  `/to-promote`, `/notices` rechazadas). La pestaña no hace ninguna petición de entregables a la red con los `PRY-EJ`.

### Criterios verificados (build real)

- **Pestaña:** «Entregables» es la cuarta de «Secciones del proyecto» y marca `aria-current` en
  `/projects/[code]/deliverables`. ✔
- **Tabla:** nombre (botón que abre el detalle), fase «6 · Obra», chip con texto de los siete estados (`PRY-EJ-003`),
  versión alineada al final y «Abrir carpeta» con `target="_blank"` y `rel="noopener noreferrer"` en todas las filas.
  Sin filas (`PRY-EJ-002`): «Aún no hay entregables…». ✔
- **Crear:** la fase sale como dato de solo lectura («La asigna el servidor») y no se envía. Enlaces rechazados en el
  cliente con «El enlace debe empezar por http:// o https:// e incluir el dominio.», `aria-invalid` y foco en el campo:
  `javascript:alert(1)`, `ftp://…`, `https://`, `http://ej emplo.example`, `mailto:…`, `//ejemplo.example/x`,
  `data:text/html,hi` y `https:///x`. Vacíos y nombre de 301 caracteres, con su mensaje. 300 caracteres sin espacios y
  un enlace en mayúsculas con espacios alrededor se aceptan (recortados), como el servidor. Sin permiso de edición
  (`PRY-EJ-002`) el servidor simulado responde 403 y se muestra como alerta con quién puede. ✔
- **Detalle y edición:** estado, versión, autor, revisor, aprobador, firmante y fecha; nombre y enlace editables solo
  con `can_edit`; un enlace `javascript:` en la edición también se rechaza junto al campo. ✔
- **Emitido sin poder editarse:** emitido, final y archivado sin formulario ni cuadros de texto, con el motivo («El
  entregable está emitido: el contenido queda congelado…») y el enlace en lectura (`target="_blank"`). ✔
- **Permisos desactivados con motivo:** en `PRY-EJ-001` (director) «Aprobar» y «Emitir» desactivados con «Solo el
  líder técnico de este proyecto puede aprobar.» / «Solo el firmante habilitado de este proyecto puede emitir.»
  (`aria-describedby`); «Archivar» habilitado. ✔
- **Emitir con confirmación:** «Una vez emitido no se podrá modificar…»; Escape o «Cancelar» la cierran y devuelven el
  foco a «Emitir»; al confirmar, la fila y el detalle pasan a «Emitido» bloqueado. ✔ (tras el fallo 1)
- **Doble clic:** en «Confirmar emisión», en «Pasar a final» y en «Crear entregable», una sola acción. ✔ (tras el fallo 1)
- **Teclado y foco:** todo alcanzable con Tab, foco visible (`outline` sólido de `--focus`), errores y avisos con
  `role="alert"`/`role="status"` que reciben el foco. ✔ (tras el fallo 2)
- **Textos largos:** nombre de 300 caracteres sin espacios y enlace largo sin desbordar la página. ✔ (tras el fallo 3)
- **320 px:** sin desplazamiento horizontal de la página; la tabla y las pestañas se desplazan dentro de su caja. ✔
  (tras los fallos 3 y 4)
- **Claro y oscuro:** tokens de tema en todos los estados (pantallazos). ✔

### Fallos encontrados (todos con test en rojo antes del arreglo)

1. **Doble clic al emitir emitía y subsanaba.** Con la API simulada (y con un servidor rápido) el primer clic de
   «Confirmar emisión» termina antes del segundo; el aviso «Entregable actualizado» empuja los botones y el segundo
   clic cae en «Subsanar»: el entregable quedaba en v2 «Subsanado». Igual con cualquier acción. Arreglo: los botones de
   transición y «Confirmar emisión» ignoran el segundo clic de un doble clic (`event.detail > 1`; el teclado da 0).
   Tests: «the second click of a double click never fires a transition» y «…on «Confirmar emisión» does not emit
   again» (`DeliverablesScreen.test.tsx`).
2. **Abrir un entregable no movía el foco ni la vista.** El detalle se pinta debajo del formulario de alta (en 1280 ×
   900 empezaba en y = 1041, fuera de la pantalla) y el foco se quedaba en la tabla. Arreglo: el detalle es una región
   «Detalle del entregable» (`tabIndex=-1`) que recibe el foco al abrirlo desde la tabla (no al crear, donde el foco va
   al aviso «Entregable creado»). Test: «opening a deliverable from the table moves the focus to its detail».
3. **Un nombre largo sin espacios ensanchaba la página a 3242 px** (la celda de la tabla y el título del panel). Arreglo:
   el nombre en la tabla con `wrap-anywhere` y ancho mínimo `min-w-48` (para no partir los nombres normales a 320 px),
   la tabla dentro de un contenedor `overflow-x-auto`, y `Panel` con `wrap-anywhere` en título y descripción. Tests:
   «a long name without spaces wraps inside its cell and the table scrolls within its panel» y, en `Panel.test.tsx`,
   «a long title or description without spaces wraps inside the panel». jsdom no mide, así que fijan las clases; el
   efecto se midió en el build (1280 y 320 px, ancho de documento igual al de la ventana).
4. **La cuarta pestaña desbordaba todas las páginas del proyecto a 320 px** (389 px de fila). Arreglo: `nav` con
   `overflow-x-auto` y pestañas sin partir. Test en `ProjectTabs.test.tsx`: «the tabs scroll sideways instead of
   widening the page on a narrow window».

Observación sin arreglar (no es criterio): el chip de estado del detalle usa tono neutro para «Aprobado», «En revisión»,
«Subsanado» y «Final», mientras que la tabla los colorea; el texto es el mismo, así que no afecta a la lectura.

### Ajustes del implementador a los tests (justificación)

- **Mensaje concreto del enlace** (`DeliverablesScreen.test.tsx`, «validates the name and the link…»): el test buscaba
  `getByText(/https?/)`, pero el formulario lleva siempre la ayuda «Obligatorio: enlace http o https a la carpeta
  oficial.», que también casa; `getByText` falla con varias coincidencias (y sin la ayuda el test pasaría con cualquier
  texto que dijera «http»). Fijar el mensaje exacto del plan es más estricto, no menos.
- **Fixture de la lista como array** (`deliverables.test.ts`, `beforeEach` de «simulated API for the PRY-EJ samples»):
  el `fetch` falso devolvía un objeto suelto, pero `GET …/deliverables` devuelve una lista y `fetchDeliverables`
  valida la forma. El test «deliverablesApiFor: … a real project goes through the API» llama a `list` por HTTP y habría
  fallado por «respuesta no válida» en vez de por lo que comprueba (que la llamada sale a la red). La fixture ahora
  imita el contrato.
- **`fetch` por método en `createDeliverablesApi`** («createDeliverablesApi uses the given request»): con una sola
  respuesta (un objeto) para las cuatro llamadas, `list` fallaba en la validación de forma antes de llegar a las demás.
  El falso responde a `GET` con una lista y al resto con un entregable, como el servidor; la aserción (ruta y método de
  las cuatro llamadas, en orden) no cambia. `init?.method` es solo el tipo de un `jest.fn` con `init` opcional.
- Además, en «accessibility» el aprobado se deriva con id y nombre propios: con `deliverable({status: "approved"})`
  compartía id y nombre con `API_DELIVERABLE_DRAFT` (claves repetidas y dos botones con el mismo nombre accesible).

### Pantallazos

Build real, datos ficticios (`ejemplo.example`, «usuario-ejemplo», «lider-ejemplo», «firmante-ejemplo»), página
completa.

- Lista con los siete estados (`PRY-EJ-003`): [`front-01-list-light.png`](screenshots/front-01-list-light.png),
  [`front-01-list-dark.png`](screenshots/front-01-list-dark.png).
- Crear con error de enlace (`ftp://…`, junto al campo): [`front-02-create-link-error-light.png`](screenshots/front-02-create-link-error-light.png),
  [`front-02-create-link-error-dark.png`](screenshots/front-02-create-link-error-dark.png).
- Creado (aviso «Entregable creado», fila nueva y detalle abierto): [`front-03-created-light.png`](screenshots/front-03-created-light.png),
  [`front-03-created-dark.png`](screenshots/front-03-created-dark.png).
- Detalle con acciones, «Emitir» desactivado con su motivo y «Archivar» habilitado (`PRY-EJ-001`):
  [`front-04-detail-actions-light.png`](screenshots/front-04-detail-actions-light.png),
  [`front-04-detail-actions-dark.png`](screenshots/front-04-detail-actions-dark.png).
- Confirmación de emitir (`PRY-EJ-003`): [`front-05-issue-confirmation-light.png`](screenshots/front-05-issue-confirmation-light.png),
  [`front-05-issue-confirmation-dark.png`](screenshots/front-05-issue-confirmation-dark.png).
- Emitido bloqueado con el motivo, sin formulario: [`front-06-issued-locked-light.png`](screenshots/front-06-issued-locked-light.png),
  [`front-06-issued-locked-dark.png`](screenshots/front-06-issued-locked-dark.png).
- 320 px con el detalle abierto: [`front-07-320px-light.png`](screenshots/front-07-320px-light.png),
  [`front-07-320px-dark.png`](screenshots/front-07-320px-dark.png).

## Front · Juez

**Veredicto: APROBADO.**

Revisado sobre `d766a25` (diff `origin/main...HEAD -- frontend docs`), con el plan («Front»), el registro del Tester y
el backend ya en `main` (`backend/app/api/deliverable_routes.py`).

### Comprobaciones propias

- `npm run lint`: 0 errores (los 2 avisos preexistentes de `__tests__/lib/auth.test.ts`).
- `npm run typecheck`: limpio. **Falla de entorno conocida:** sin `@playwright/test` en el `node_modules` compartido
  fallan `e2e/staging-smoke.spec.ts` y `playwright.config.ts` (ajenos a RGB-36). Como el Tester, se enlazó
  temporalmente `node_modules/@playwright/test` en la raíz del worktree al del worktree `staging` y se borró al terminar.
- `npm test -- deliverables ProjectTabs Panel`: **13 suites, 324 tests en verde**.
- Prueba de mutación: con `isRepeatClick` y el foco del detalle desactivados, 3 tests de «tester findings» pasan a rojo
  (los dos de doble clic y el del foco); restaurado después. Los tests de los arreglos prueban de verdad el arreglo.

### Contrato con el backend

- Rutas y métodos iguales: `GET`/`POST /api/projects/{code}/deliverables`, `PATCH …/{id}`, `POST …/{id}/transitions`
  con `{action}`; código e id codificados en la ruta.
- Cuerpos: el alta envía solo `name` y `folder_link` (la fase la pone el servidor); la edición solo los campos
  cambiados (los únicos que admite `EDITABLE_FIELDS`).
- Respuesta: la validación de forma (`isDeliverable`) casa con `_deliverable_json` (incluidos `issued_at` nulo y
  `permissions.{can_edit, actions}`); los siete estados y las siete acciones con los valores del enum; las transiciones
  por estado y su orden coinciden con `TRANSITIONS` y `permissions_for` (subsanado no se archiva, como el servidor).
- Errores: `ApiError` lee `detail.{code,message,field}`; `invalid_link` y `invalid_field` con `field` van junto al
  campo; 403 `forbidden`, 409 `invalid_transition`/`deliverable_locked` y 404 como aviso con el mensaje del servidor.
- Permisos: la pantalla nunca decide; pinta las transiciones válidas del estado y habilita solo las de
  `permissions.actions`; la edición depende de `can_edit`. La API simulada replica las reglas (incluidos los efectos de
  aprobar, devolver, emitir y subsanar sobre revisor, aprobador, firmante, fecha y versión).

### Criterios del plan

- Pestaña «Entregables» (cuarta, `aria-current`): ✔. Tabla con nombre, fase «n · Nombre», chip con texto, versión al
  final y enlace con `target="_blank"` y `rel="noopener noreferrer"`; vacío con mensaje: ✔.
- Crear con validación espejo (http/https con dominio, sin espacios, 300 caracteres) y errores del servidor junto al
  campo; fase en solo lectura y fuera del cuerpo: ✔.
- Detalle con estado, versión, intervinientes y fechas; edición solo con `can_edit`; emitido/final/archivado bloqueados
  con el motivo visible: ✔.
- Acciones desactivadas con el motivo y quién puede (`aria-describedby`); emitir pide confirmación («Una vez emitido no
  se podrá modificar…»), Escape/Cancelar la cierran y devuelven el foco a «Emitir»: ✔.
- API simulada sin red para los `PRY-EJ-*` con reparto ficticio de permisos: ✔.
- Código, tests y datos de prueba en inglés; textos de interfaz en español: ✔. Solo tokens de tema (sin hex, `rgb()`
  ni colores de paleta en los componentes): ✔. Avisos con `role="status"`/`role="alert"` y foco, etiquetas reales,
  `aria-invalid`/`aria-describedby`, foco visible del tema, `jest-axe` sin violaciones: ✔. Datos ficticios
  (`ejemplo.example`, `usuario-ejemplo`, «(ejemplo)»): ✔.

### Fallos del Tester y ajustes a los tests

- Los cuatro arreglos (doble clic con `event.detail > 1`, foco al detalle, `wrap-anywhere`/`min-w-48`/contenedor con
  desplazamiento, pestañas con `overflow-x-auto`) son mínimos y cada uno tiene su test. Los de maquetación fijan clases
  porque jsdom no mide; es aceptable porque el efecto se midió en el build y los pantallazos a 320 px lo confirman.
- Los cuatro ajustes a los tests están bien justificados y **no debilitan** nada: el mensaje exacto es más estricto que
  `/https?/` (que además casaba con la ayuda); las dos fixtures de `fetch` ahora imitan el contrato real (lista en
  `GET`) y mantienen las aserciones; el aprobado con id y nombre propios evita claves y nombres accesibles repetidos.

### Pantallazos

Los 14 (`front-01`…`front-07`, claro y oscuro) existen, se ven bien, usan datos ficticios y corresponden al cambio:
lista con los siete estados, error de enlace junto al campo, creado con aviso y detalle, «Emitir» desactivado con su
motivo, confirmación de emitir, emitido bloqueado con el motivo y 320 px sin desbordar.

### Observaciones (no bloquean)

1. La confirmación de emitir es un bloque en línea (`role="group"`), no un `alertdialog` modal; cumple el criterio
   («pide confirmación») con foco, Escape y retorno del foco, pero un `alertdialog` sería más explícito para lectores
   de pantalla.
2. El chip del detalle usa tono neutro para varios estados que la tabla colorea (ya lo anotó el Tester); el texto es
   el mismo.
3. A 320 px la pestaña activa «Entregables» queda fuera de la vista dentro de la fila desplazable (el MVP es de
   escritorio).
4. Este registro no tiene una sección de implementación del front (el commit `11bd142` la dejó sin escribir); conviene
   añadir una línea con lo que hizo el Desarrollador al cerrar la tarea.
