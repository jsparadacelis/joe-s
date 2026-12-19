# RGB-60 · Acelerar la suite de tests de integración del backend

Tarea en Notion: «Acelerar la suite de tests de integración del backend» (RGB-60, primera parte).

## Medición de partida

- 5634 tests. En CI `pytest backend` tarda ~8 min (job backend ~8,5 min); en local ~24,6 min.
- ~1125 tests usan Postgres mediante `schema_url` (75 archivos). Cada uno crea su esquema,
  aplica las 25 migraciones (~0,5 s) y lo borra; un test con Postgres cuesta ~0,9 s.
- Los tests unitarios son casi gratis.

## Objetivo de esta parte

1. Migrar una sola vez por sesión y por worker de xdist: esquema por worker con `worker_id`,
   migraciones aplicadas una vez y limpieza por test sin recrear el esquema.
2. Los tests que prueban migraciones, el esquema o crean/borran objetos (migraciones parciales,
   tablas ad hoc, roles, datos de semilla que necesitan esquema limpio) usan un esquema propio
   con migraciones reales (`fresh_schema_url`).
3. Paralelizar con `pytest-xdist` y repartir en CI en 3 grupos con `pytest-split`.

## Diseño

### Schemas reutilizables (`schema_url`)

- `_worker_schema` (sesión): crea `t_<worker>_<hex>`, aplica `MIGRATIONS_DIR` una vez y lo borra
  al terminar la sesión. Un advisory lock de Postgres serializa la aplicación entre workers
  porque las migraciones crean roles globales del clúster (evita carreras con un Postgres limpio
  en CI).
- `schema_url`: mantiene la interfaz `(url, schema)`; en el teardown de cada test vacía las
  tablas de negocio del esquema del worker:
  - `TRUNCATE ... RESTART IDENTITY CASCADE` de todas las tablas de `current_schema()`, salvo
    `schema_migrations` y `phase_config`.
  - `phase_config` es la única tabla con filas sembradas por las migraciones (migración `004`):
    8 filas de referencia que se conservan. `schema_migrations` también se conserva.
  - En la conexión de limpieza, dentro de la transacción, se usa
    `SET LOCAL session_replication_role = replica` para que no salten los disparadores
    `reject_alteration`/auditoría al truncar tablas insert-only; al hacer commit/cerrar la
    transacción vuelve a `origin` y los disparadores siguen habilitados (se comprueba con un
    test). La conexión de limpieza es de sesión y exclusiva del fixture, para no pagar una
    conexión nueva por test.
- Los fixtures `url` que solo servían para migrar dejan de llamar a `apply_migrations`; el
  esquema compartido ya viene migrado.

### Schemas propios (`fresh_schema_url`)

Crea un esquema vacío y único por test y lo borra al terminar (sin migrar automáticamente; el
test aplica las migraciones reales que necesite, totales o parciales). Depende de `_worker_schema`
para garantizar que los roles globales ya existen antes de migraciones concurrentes. Se usa en:

- `backend/tests/shared/test_migrate.py`
- `backend/tests/shared/test_schema_migrations_protected.py`
- `backend/tests/shared/test_rls_check.py`
- `backend/tests/shared/test_rls.py`
- `backend/tests/shared/test_reset_staging.py`
- `backend/tests/shared/test_seed_demo.py`
- `backend/tests/shared/test_seed_dev.py`
- `backend/tests/lifecycle/infrastructure/test_next_milestone_postgres.py` (`before_020`)
- `backend/tests/lifecycle/infrastructure/test_schema.py` (`before_021`)

`test_schema_migrations_protected.py` serializa la creación de los roles `anon`/`authenticated`
con un advisory lock para que varios workers no intenten crearlos a la vez en un clúster limpio.

### Consultas por nombre de tabla

Los tests de RLS de `plot_cache`, `pv_cache`, `terrain_cache` y `relief_cache` consultaban
`pg_class` solo por `relname`; con varios workers/schemas coexistiendo devuelven una fila por
esquema. Se filtra por `relnamespace = current_schema()::regnamespace`, como el resto de tests.

## Archivos

- `backend/tests/conftest.py`: fixtures de sesión por worker, `schema_url`, `fresh_schema_url`.
- `backend/tests/support/database.py`: limpieza del esquema (`truncate_schema`) y helper de URL.
- `backend/tests/shared/test_schema_fixtures.py`: tests del fixture y de la limpieza (conserva
  `phase_config`/`schema_migrations`, no deja disparadores desactivados, esquema fresco vacío).
- Fixtures `url`/`base_url` de los archivos con `schema_url`: quitar `apply_migrations` y su
  import si queda sin uso.
- Fixtures de los archivos de la lista `fresh_schema_url`: cambiar la dependencia.
- Tests de RLS de las cuatro cachés: filtrar `pg_class` por esquema actual.
- `backend/requirements-dev.txt`: `pytest-xdist` y `pytest-split` con versiones fijadas.
- `backend/.test_durations`: duraciones para `pytest-split --store-durations`.
- `.github/workflows/ci.yml`: matriz `group: [1, 2, 3]`, `pytest backend -n auto --splits 3
  --group ... --splitting-algorithm least_duration`; ruff en el grupo 1.
- `docs/plans/RGB-60/implementation_log.md`: medidas antes/después y verificación.

## Criterios de aceptación

1. Un solo esquema y una sola aplicación de migraciones por worker y sesión.
2. Cada test empieza sin datos de negocio, conserva `phase_config` y `schema_migrations`, y los
   disparadores/RLS siguen activos.
3. Los tests de migraciones/esquema/roles usan esquema propio y migraciones reales.
4. `ruff check`, `ruff format --check`, `pytest backend -n auto` y los 3 grupos de
   `--splits 3 --group N` pasan contra Postgres real (incluida RLS).
5. Ningún test se salta, debilita ni depende del orden.
6. Medidas de suite completa en serie y con `-n auto` documentadas.
