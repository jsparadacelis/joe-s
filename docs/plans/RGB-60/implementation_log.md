# RGB-60 · Implementación (primera parte: integración rápida en Postgres)

## Medidas de partida

- Suite completa: 5634 tests; `pytest backend` en CI ~8 min (job `backend` ~8,5 min) y en local
  ~24,6 min en serie.
- 75 archivos y ~1125 tests usan Postgres real mediante `schema_url`. Cada test creaba su esquema
  `t_<uuid>`, aplicaba las 25 migraciones (~0,5 s medida: 529 ms la primera vez) y lo borraba.
- `test_postgres_projects.py` (25 tests): 18,66 s (19,51 s de pared).
- `apply_migrations` sobre un esquema ya migrado cuesta ~20,5 ms de media (consulta
  `schema_migrations`), aunque no aplique nada.

## Cambio

### Esquema reutilizable por worker (`backend/tests/conftest.py`)

- `_worker_schema` (sesión): crea `t_<worker>_<hex>` (`PYTEST_XDIST_WORKER`, `master` en serie),
  aplica `MIGRATIONS_DIR` una sola vez bajo un advisory lock de Postgres (las migraciones crean
  roles globales del clúster) y borra el esquema al terminar la sesión.
- `schema_url` conserva la interfaz `(url, schema)`. En el teardown de cada test se vacía el
  esquema con `truncate_schema` (`backend/tests/support/database.py`) reutilizando una conexión
  de sesión del fixture:
  - `TRUNCATE ... RESTART IDENTITY CASCADE` de todas las tablas de `current_schema()` salvo
    `phase_config` (8 filas de referencia sembradas por la migración `004`) y `schema_migrations`.
  - La limpieza va en una transacción con `SET LOCAL session_replication_role = replica` para
    saltar los disparadores `reject_alteration`/auditoría de tablas insert-only; al cerrar la
    transacción la sesión vuelve a `origin` y se comprueba que no queda desactivada.
- `fresh_schema_url` crea un esquema vacío propio por test y lo borra al terminar, sin migrar
  automáticamente. Depende de `_worker_schema` para que los roles globales ya existan.

### Tests con esquema propio y migraciones reales

Usan `fresh_schema_url`:

- `backend/tests/shared/test_migrate.py`
- `backend/tests/shared/test_schema_migrations_protected.py` (crea `anon`/`authenticated` bajo un
  advisory lock para evitar carreras entre workers en un clúster limpio)
- `backend/tests/shared/test_rls_check.py`
- `backend/tests/shared/test_rls.py` (crea la tabla ad hoc `note`)
- `backend/tests/shared/test_reset_staging.py`
- `backend/tests/shared/test_seed_demo.py`
- `backend/tests/shared/test_seed_dev.py`
- `backend/tests/lifecycle/infrastructure/test_next_milestone_postgres.py` (`before_020` aplica
  migraciones parciales)
- `backend/tests/lifecycle/infrastructure/test_schema.py` (`before_021` aplica migraciones
  parciales)

Los fixtures `url`/`base_url` del resto de archivos dejan de llamar a `apply_migrations` sobre el
esquema compartido ya migrado (decisión tomada tras medir el no-op de ~20 ms; el esquema de sesión
ya está migrado). `apply_migrations` no cambia.

### Aislamiento de tablas en consultas `pg_class`

Los 4 tests de RLS de `external_data` (`plot_cache`, `pv_cache`, `terrain_cache`, `relief_cache`)
buscaban la tabla en `pg_class` solo por `relname`; con varios esquemas de worker coexistiendo
devuelven una fila por esquema. Se añade `relnamespace = current_schema()::regnamespace`, igual que
el resto de tests de esquema, sin cambiar lo que se comprueba. Esto corrige además el fallo conocido
anotado en `docs/estado.md` cuando dos ejecuciones comparten base.

### Tests de los fixtures

`backend/tests/shared/test_schema_fixtures.py` verifica que `schema_url` ya viene migrado con
`phase_config`/`schema_migrations` y sin datos de negocio, que `truncate_schema` vacía tablas
insert-only y conserva las filas de referencia, que deja los disparadores habilitados y el rol de
replicación en `origin`, y que `fresh_schema_url` empieza vacío y admite las migraciones reales.

### Dependencias, tiempos y CI

- `backend/requirements-dev.txt`: `pytest-xdist==3.9.0` y `pytest-split==0.11.0`.
- `backend/.test_durations`: generado con `--store-durations` para las 5638 pruebas.
- `.github/workflows/ci.yml`: job `backend-tests` (`name: backend-tests (N)`) con matriz
  `group: [1, 2, 3]`, ejecuta
  `pytest backend -n auto --splits 3 --group N --splitting-algorithm least_duration
  --durations-path backend/.test_durations`; `ruff check` y `ruff format --check` solo en el grupo 1.
- `.github/workflows/ci.yml`: la regla del repo exige un check llamado exactamente `backend` y con
  la matriz los checks salían como `backend (1)`, `backend (2)` y `backend (3)`, así que el PR
  quedaría bloqueado; se añade un job `backend` (`needs: backend-tests`, `if: always()`) que falla
  salvo que `needs.backend-tests.result == 'success'`.

## Verificación

- `ruff check backend`: limpio.
- `ruff format --check backend`: limpio (612 archivos).
- `pytest backend -n auto --store-durations --durations-path backend/.test_durations` con Postgres
  real local: **5638 passed** en 363,50 s (364,74 s de pared).
- `test_postgres_projects.py` (25 tests): 9,57 s (10,51 s de pared), frente a 18,66 s antes.
- Grupos de CI con `--splits 3 --group N --splitting-algorithm least_duration`:
  - grupo 1: 1878 passed en 100,44 s.
  - grupo 2: 1880 passed en 109,51 s.
  - grupo 3: 1880 passed en 95,86 s.
- Ningún test saltado o debilitado; sin esquemas `t_*` huérfanos al terminar.
- Suite completa en serie: **5638 passed** en 971,61 s (16 min 11 s; 975,00 s de pared), frente
  a ~24,6 min antes del cambio.

## Segunda parte: fakes en rutas

Objetivo: que el contrato HTTP de las rutas (validaciones, permisos por rol, errores, auditoría
de rechazos) corra sobre repositorios en memoria y que en Postgres queden solo el camino feliz de
extremo a extremo, el aislamiento entre estudios (RLS), los viajes por petición
(`test_request_round_trips_postgres.py`, sin tocar) y lo que depende de CHECK/UNIQUE/disparadores/FK.

### Piezas

- `backend/tests/support/in_memory.py`: `FakeDatabase` (estado compartido de todos los contextos,
  transacción con instantánea y rollback) y los fakes de brief, anteproyecto, ciclo de vida, datos
  técnicos, roles de proyecto y auditoría. `RowRefused` es la escritura que Postgres rechaza (FK
  compuesta `(study_id, project_id)` hacia otro estudio o `study_id` distinto del de la
  transacción, por RLS).
- `backend/tests/support/fake_opportunity.py`: scoring, ajustes de scoring y de plan, planes.
- `backend/tests/support/fake_documents.py`: entregables, versiones emitidas, directorio de
  entregables y registro de cambios.
- `backend/tests/support/fake_risks.py`: riesgos e incidencias, decisiones, alertas de datos
  técnicos (recalculadas con `sheet_alerts`) y miembros del estudio.
- `backend/tests/support/fake_app.py`: la app real con los casos de uso reales cableados sobre los
  fakes (una transacción del `FakeDatabase` por petición, como las raíces de composición). Cada
  override es una línea; `Ports` reúne los fakes de una unidad de trabajo.

### Auditoría de los cuatro grupos ya migrados

Comparando los tests de `origin/main` de cada `*_postgres.py` con la unión de `*_fakes.py` y
`*_postgres.py` (por nombre y aserción por aserción):

| Grupo | main (Postgres) | ahora Postgres | ahora fakes | Notas |
| --- | --- | --- | --- | --- |
| brief | 75 | 14 | 61 | Sin pérdidas. Había un test de aislamiento duplicado en Postgres (`TestPromote` y `TestRejections`); se quita la copia. |
| anteproyecto | 82 | 12 | 74 | Sin pérdidas; 4 escenarios están en los dos lados (el de Postgres como e2e). |
| scoring | 33 | 3 | 32 | Sin pérdidas; 2 escenarios en los dos lados. |
| start/plan | 39 | 4 | 37 | Sin pérdidas; `get_plan` de proyecto desconocido u otro estudio se parte en dos (fakes y Postgres). |

Aserciones que se habían debilitado al pasar a fakes y se restauran:

- brief (403 sin autoridad y 422 por entrada inválida): comprobaban solo la primera fila de
  `exit_deliverables`; vuelven a exigir que haya exactamente una con el brief original.
- anteproyecto (`test_it_never_changes_the_phase`): comprobaba solo el entregable de la fase 3;
  vuelve a exigir que sea el único.
- start (`test_changing_templates_and_weights_afterwards_does_not_alter_what_was_frozen`): la foto
  de lo congelado guardaba referencias a los mismos diccionarios y no podía detectar una mutación;
  ahora es una copia profunda (y `FakeLifecycle.freeze` guarda una copia del contenido).

### Tests de contrato (`backend/tests/contracts/`)

`conftest.py` parametriza el fixture `backend` con `["fake", "postgres"]`. La variante Postgres
siembra el esquema del worker (`schema_url`) como propietario y abre cada unidad de trabajo con
`study_transaction`, así que la RLS aplica como en una petición. Los mismos escenarios corren
contra cada fake y su adaptador: guardar/leer, no encontrado (incluidos ids que no son uuid),
orden de los listados, rollback de una unidad que falla y, sobre todo, aislamiento entre estudios
(otro estudio no ve las filas, y sus escrituras no hacen nada o se rechazan, igual que en Postgres).

| Archivo | Fakes ↔ adaptadores |
| --- | --- |
| `test_audit_contract.py` | `FakeAuditLog` ↔ `PostgresAuditLog` |
| `test_technical_data_contract.py` | `FakeTechnicalData` ↔ `PostgresTechnicalData` |
| `test_deliverable_drafts_contract.py` | `FakeBriefs`, `FakePreliminaryPackages` ↔ `PostgresBriefs`, `PostgresPreliminaryPackages` |
| `test_lifecycle_contract.py` | `FakeLifecycle` ↔ `PostgresLifecycle` |
| `test_project_roles_contract.py` | `FakeProjectRoleReader` ↔ `PostgresProjectMembers` |
| `test_opportunity_contract.py` | `FakeScorings`, `FakeScoringSettings`, `FakePlanSettings`, `FakeProjectPlans` ↔ `opportunity.infrastructure` |
| `test_documents_contract.py` | `FakeDeliverables`, `FakeDeliverableDirectory`, `FakeChangeRequests` ↔ `deliverables`/`changes.infrastructure` |
| `test_risks_contract.py` | `FakeRisks`, `FakeDecisions`, `FakeTechnicalDataAlerts` ↔ `PostgresRisks`, `PostgresDecisions`, `TechnicalDataAlerts` |

Divergencias que encontraron (rojo en la variante `fake`, verde en `postgres`) y se corrigieron en
los fakes:

- `FakeTechnicalData.save`/`record_query`, `FakeLifecycle.freeze`/`record_promotion` sobre un
  proyecto de otro estudio no hacían nada; Postgres las rechaza (FK compuesta o RLS). Ahora lanzan
  `RowRefused`. `FakeScorings.add`/`FakeProjectPlans.add` lanzaban `KeyError` y no miraban el
  `study_id` de la fila; ahora `RowRefused` también cuando el `study_id` no es el del estudio.
- `FakeAuditLog.record` aceptaba eventos de otro estudio; Postgres los rechaza por RLS.
- `FakeTechnicalData.load` y `FakeLifecycle.next_version` leían filas de otro estudio.
- `FakeLifecycle.discarding_decision` devolvía la última insertada; Postgres devuelve la más
  reciente por fecha (`created_at`, que es `coalesce(recorded_at, now())`). El fake sella ahora la
  fecha igual.

Hallazgo de la variante Postgres: dos filas creadas en la misma transacción comparten
`created_at` (`now()` es la hora de la transacción) y los listados «en orden de creación» las
desempatan por uuid aleatorio. En la API no pasa (una petición crea una fila), así que los
contratos crean cada fila en su propia unidad de trabajo.

### Coste real de un test de ruta: la primera petición de cada app

Al medir, los tests sobre fakes tardaban ~0,6 s cada uno, casi lo mismo que en Postgres. El
perfil mostró que no es la base de datos: FastAPI construye las rutas efectivas de cada router
incluido en la primera petición de cada app (`_IncludedRouter.effective_candidates`, ~0,5 s), y
cada test creaba una app nueva por cliente. `fake_client` cachea ahora la app por sus ajustes y
reinstala los overrides en cada llamada (mismo `FakeDatabase` del test); los 204 tests de los
cuatro grupos pasaron de 86,6 s a ~20 s en un solo proceso. La URL de base de datos de la app falsa
apunta a un host inexistente, así que una ruta sin override falla en vez de tocar Postgres. Los
tests de rutas que siguen en Postgres pagan aún ese coste por cliente; cachear también allí la app
por ajustes es la siguiente mejora obvia (fuera de esta parte).

### Rutas migradas en esta parte

| Archivo | main (Postgres) | ahora Postgres | ahora fakes | Se queda en Postgres |
| --- | --- | --- | --- | --- |
| entregables | 25 | 2 | 23 | ciclo documental completo con versiones emitidas inmutables; otro estudio |
| cambios | 34 | 2 | 32 | flujo propuesto→analizado→aprobado→implementado con auditoría; otro estudio |
| riesgos y decisiones | 19 | 4 | 15 | riesgo que pasa a incidencia; cadena de decisiones (`supersedes` único); responsable de otro estudio; otro estudio |

Con los cuatro grupos anteriores, las rutas de siete archivos pasan de 307 tests en Postgres
(`origin/main`) a 41 en Postgres y 274 sobre fakes, más 130 tests de contrato (65 en cada
variante).

### Medidas

Tests que usan base de datos (los que piden `schema_url`, `fresh_schema_url` o `database_url`,
directa o indirectamente): se cuentan como los que se saltan al correr la suite sin
`DATABASE_URL` (`pytest backend -n auto` con `DATABASE_URL` sin definir).

| | Total | Con BD | Sin BD |
| --- | --- | --- | --- |
| `origin/main` | 5638 | 1357 | 4281 |
| esta rama | 5776 | 1156 (65 son contratos) | 4620 |

Duraciones por test (`backend/.test_durations`, guardadas con `--store-durations` y `-n auto`)
de los siete grupos de rutas: 345,6 s en `origin/main` frente a 82,2 s ahora (Postgres + fakes),
más 47,4 s de los contratos. La suma de toda la suite baja de 1847 s a 1378 s (incluye ruido de
otros archivos, como `test_seed_demo.py`, que oscila mucho con la carga).

Tiempo de pared de `pytest backend -n auto` con Postgres local, alternando las dos ramas en la
misma máquina (8 núcleos, carga de fondo ~7):

| Ronda | `origin/main` | esta rama |
| --- | --- | --- |
| 1 | 368,2 s | 228,8 s |
| 2 | 374,0 s | 227,9 s |

Las mediciones sueltas son ruidosas: con otra suite corriendo a la vez contra el mismo Postgres
salieron 279,8 s (main) y 333,6 s (rama); por eso la tabla alterna las ramas.

`.test_durations` se regenera con `--store-durations --durations-path backend/.test_durations` en
esta rama y se podan las entradas de tests que ya no existen (pytest-split las conserva al
fusionar): 5776 entradas, las mismas que tests recogidos.

## Compactación de unitarios

Pedido: juntar en tests más grandes los tests unitarios (`backend/tests/**/domain/` y
`backend/tests/**/application/`) que repiten el mismo arrange y comprueban aspectos del mismo
comportamiento, y convertir en `pytest.mark.parametrize` los que solo cambian un dato de entrada.
Sin tocar código de producción, infraestructura, api ni tests con Postgres; sin convertir
`parametrize` en bucles; sin juntar comportamientos distintos («acepta X» con «rechaza Y»).

### Criterio

- **Mismo arrange, mismo resultado:** los tests que construyen el mismo objeto o llaman al mismo
  caso de uso con los mismos mocks y miran cada uno un campo distinto se unen en uno con todas las
  aserciones y un nombre que describe el comportamiento completo (p. ej. crear, ver los permisos y
  auditar; leer sin bloquear y sin escribir).
- **Mismo comportamiento, distinto dato:** funciones casi idénticas pasan a un `parametrize` con
  `id` legible (rechazos de una misma regla, umbrales, desviaciones del plan).
- Para encontrar candidatos se agruparon con un script AST las funciones de un mismo archivo/clase
  cuyo bloque arrange+act era idéntico; se descartaron las parejas de comportamientos distintos
  (p. ej. «es inmutable» frente a «guarda los campos»).

### Archivos tocados (36)

changes (dominio y casos de uso), opportunity (ficha: dominio, editar, leer, promover; scoring;
plan; plan propuesto; arrancar proyecto), external_data (parcela, relieve, catastro, geometría),
timing (reloj, semáforo, tiempos del proyecto, pausas), study (miembros), lifecycle (promoción,
próximo hito, proyecto), risks (dominio y casos de uso), technical_data (hoja, escritura, consultar
de nuevo), portfolio (consultas), briefing (dominio, leer, promover, foto técnica), preliminary
(leer y promover), deliverables (crear).

### Medidas (domain + application, 100 archivos)

| Medida | Antes | Después |
| --- | --- | --- |
| Funciones `def test_` | 1603 | 1467 (−136) |
| Casos recogidos (`pytest --co`) | 3165 | 3090 (−75) |
| `assert` en el texto | 2519 | 2465 |
| `pytest.raises` en el texto | 329 | 302 |
| `.assert_*` de mocks en el texto | 427 | 425 |
| `assert` ejecutados (por caso recogido) | 4997 | 5035 (+38) |
| `pytest.raises` ejecutados (por caso) | 881 | 877 (−4) |
| `.assert_*` ejecutados (por caso) | 668 | 681 (+13) |

El recuento textual baja porque un `parametrize` escribe una vez la aserción que antes se repetía
en cada función; la medida que importa es la ponderada por caso recogido (cada aserción del cuerpo
× los casos que la ejecutan), que sube. Las únicas bajas son duplicados exactos:

- `pytest.raises` −4: dos tests con el mismo act fallido unidos en uno (catastro y geometría:
  «no usa caché caducada» + «no abre sesión de escritura»; anteproyecto: rechazo del servicio +
  sin auditoría de congelado; ficha: referencia catastral corta, mensaje de formato + nombre del
  campo).
- `assert` −3 sobre los duplicados: `can_promote is True` del brief (ya cubierto por
  `(can_edit, can_promote) == (True, True)` en el mismo test), `project.active is True` del
  proyecto activo (dos tests idénticos) y la desviación 0,0 de `time_tracking` (dos tests con arrange
  y aserción idénticos: «fases cerradas iguales al plan» y «la fase sin terminar no da crédito», que
  quedan como un caso con ambos nombres en el `id`).

### Fusiones representativas

- `opportunity/application/test_update_project_sheet.py`: «devuelve el semáforo calculado»,
  «las claves no tocadas sobreviven» y «el proyecto se lee con bloqueo» hacían la misma edición de
  `contact`; ahora es `test_the_returned_sheet_keeps_the_untouched_keys_and_calculates_the_traffic_light`.
  «Sin autoridad» (4 roles) y «un rol sin autoridad se rechaza y audita» (solo director de proyecto)
  se juntan en el `parametrize` de los 4 roles con todas las aserciones de auditoría.
- `lifecycle/application/test_promotion_service.py`: mover de fase, registrar la promoción y abrir
  la siguiente, auditar, bloquear el proyecto y el `recorded_at` eran cinco tests sobre el mismo
  `promote`; ahora es uno. Los `recorded_at` de retener y descartar pasan a sus tests de retener y
  descartar, que ya tenían el mismo arrange.
- `timing/domain/test_time_tracking.py`: seis tests de `InvalidSpan` (fin antes del inicio, fase
  desconocida, repetida, solapada, dos abiertas, empieza después de la fecha) son ahora
  `test_inconsistent_phase_spans_are_rejected` con un `id` por caso; las cuatro desviaciones son un
  `parametrize` sobre el fin de la fase 1 y la fecha de referencia.

### Verificación

- `ruff check backend` y `ruff format --check backend`: limpios.
- `pytest backend -n auto` con Postgres real: **5776 passed**. Sin `DATABASE_URL`: 4620 passed y
  1156 saltados (los de base de datos), en 83,7 s.
- Ningún test saltado ni debilitado; los tests de `domain/` y `application/` no se tocan.

- `pytest` de domain + application tras cada archivo: en verde.
- Suite completa con Postgres (`DATABASE_URL=… pytest backend -n auto -q`): **5563 passed** en 281,71 s (antes 5638; la diferencia, −75, son exactamente los casos fusionados de domain + application).
- `backend/.test_durations` no se ha regenerado: los ids renombrados o fusionados quedan como
  entradas sin uso y los nuevos toman la duración media en `pytest-split`, que no afecta al
  resultado, solo al reparto entre grupos.
