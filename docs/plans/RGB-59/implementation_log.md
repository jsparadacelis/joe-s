# RGB-59 · La siembra comprueba el entorno antes de migrar

Sale de la revisión de RGB-7: `scripts/seed-demo.sh` aplicaba las migraciones antes de que
`assert_demo_target` rechazara un destino no local. La semilla se negaba, pero las migraciones ya
habían tocado la base (incluida producción).

## Cambio

- `backend/app/shared/seed_demo.py`: nueva opción `--check-only`. Hace las mismas comprobaciones
  que la siembra (`DEV_STUDY_ID` distinto del de la demo y `assert_demo_target`) y sale con 0 sin
  conectar ni sembrar.
- `scripts/seed-demo.sh`: ejecuta `python -m backend.app.shared.seed_demo --check-only "$@"` antes
  de `docker compose up` y de `python -m backend.app.shared.migrate`. Si el destino se rechaza,
  `set -e` corta el script y `schema_migrations` no cambia.
- `docs/despliegue.md`: documentado el orden en «Datos de demostración».

## Tests

- `backend/tests/shared/test_seed_demo_guard.py`: `--check-only` acepta un destino local sin
  llamar a `seed_demo`, y rechaza producción y Supabase sin llamarlo. Rojos antes del cambio.
- `frontend/__tests__/package-scripts.test.ts`: el script ejecuta `--check-only` antes de
  `shared.migrate`. Rojo antes del cambio.

## Verificación

- `pytest backend/tests/shared/test_seed_demo_guard.py`: 42 en verde.
- `pytest backend/tests/shared`: 102 en verde, 78 saltados.
- `pytest backend/tests/shared/test_seed_demo.py` con Postgres real (`DATABASE_URL` local, esquemas
  efímeros): 39 en verde, incluida la idempotencia de la siembra.
- `npx jest __tests__/package-scripts.test.ts`: 4 en verde.
- Suite completa: backend 2903 en verde (882 saltados), front 137 suites / 3000 tests.
- Prueba manual de la CLI: `ENVIRONMENT=production` → código 1; `ENVIRONMENT=development` con un
  host local → código 0. `bash -n scripts/seed-demo.sh` limpio.
- `npm run typecheck` y `eslint` del test tocado, limpios.

No se ejecutó el `npm run seed` completo (pip + docker + migración) en esta pasada; sí el comando
`--check-only` y la siembra sobre Postgres real por separado.
