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
