# SEC-2: log

## 2026-12-23

- Plan escrito antes de tocar código en `docs/plans/SEC-2/plan.md`.
- Rojo: `backend/tests/shared/test_function_grants.py` reproduce los permisos por defecto de Supabase (`anon`, `authenticated`, `service_role` con `EXECUTE` directo en todas las funciones del esquema y `ALTER DEFAULT PRIVILEGES` del migrador). Antes de la 027, `anon` ejecuta `resolve_member` y las funciones auxiliares quedan expuestas; también falla el caso de propietario no superusuario.
- Verde: migración nueva `backend/migrations/027_function_grants.sql` (no se editaron migraciones aplicadas):
  - revoca `EXECUTE` sobre `resolve_member(text, text)` a `PUBLIC`, `anon`, `authenticated` y `service_role` cambiando temporalmente a su dueño con `SET LOCAL ROLE` y `RESET ROLE` (los roles de Supabase solo se tocan si existen);
  - revoca `EXECUTE` en las funciones auxiliares y deja `app_study_id()` con `EXECUTE` explícito para `rgb_app`, `rgb_api` y `rgb_member_resolver`;
  - revoca los privilegios por defecto de funciones al rol que migra (global y por esquema) para `PUBLIC` y los tres roles de la API;
  - termina con un bloque que lanza una excepción si alguna función de `current_schema()` sigue siendo ejecutable por `PUBLIC` o por `anon`/`authenticated`/`service_role`.
- Comprobación local con PostgreSQL 16.15 en el puerto 54329:
  - `ALTER DEFAULT PRIVILEGES ... IN SCHEMA <esquema> REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC` no sirve por sí solo: PostgreSQL concede `EXECUTE` a `PUBLIC` por defecto a nivel global y los privilegios por esquema se suman a los globales. Hay que revocarlo también a nivel global para el rol que migra.
  - El propietario no superusuario de la prueba no hereda `rgb_member_resolver` (`REVOKE INHERIT OPTION`), así que la revocación solo funciona con `SET LOCAL ROLE rgb_member_resolver`; la asignación directa de privilegios sobre la función falla con `permission denied`.
  - Los disparadores de auditoría e inmutabilidad siguen funcionando aunque `rgb_app` no tenga `EXECUTE` sobre sus funciones.
- Tests nuevos: `backend/tests/shared/test_function_grants.py` (13 tests): roles de la API bloqueados, ACL de `resolve_member`, activación de invitación y auditoría reales, inmutabilidad, funciones auxiliares, `app_study_id` y RLS, funciones futuras, y el caso de propietario no superusuario. Los dos fixtures de roles usan el mismo advisory lock que SEC-1 (`hashtext('rgb_test_api_roles')`) y limpian roles, esquemas y privilegios por defecto.
- Ajuste en `backend/tests/shared/test_schema_migrations_protected.py`: el fixture mantiene el advisory lock durante todo el test y elimina `anon`/`authenticated` al terminar, para no chocar con los tests nuevos de roles globales.
- Verificación local:
  - `DATABASE_URL=postgresql://rgb:rgb@localhost:54329/rgb .venv-back/bin/pytest backend/tests/shared/test_function_grants.py -q`: 13 passed.
  - `DATABASE_URL=postgresql://rgb:rgb@localhost:54329/rgb .venv-back/bin/pytest backend -n 4 -q`: 5976 passed, 7 warnings, 203.62 s.
  - `.venv-back/bin/ruff check backend`: All checks passed.
  - `.venv-back/bin/ruff format --check backend`: 666 files already formatted.
- No se tocó el frontend, no se desplegó nada y no se accedió a producción ni a staging.

## Sin verificar

- La migración 027 no se ha aplicado en Supabase. No se ha reconstruido ni ejecutado el Job `rgb-migrar`, ni se ha consultado el asesor de seguridad tras migrar.
- El salto a producción se ha simulado en local con roles y privilegios por defecto equivalentes; en la revisión se comprobó en producción, solo leyendo, que `postgres` puede asumir `rgb_member_resolver`, que los permisos por defecto son los simulados y que solo existen las siete funciones conocidas.
- No se ha actualizado Notion ni `docs/estado.md`.

## Dudas

- `app_study_id()` mantiene `EXECUTE` para `rgb_api` porque antes lo tenía a través de `PUBLIC` y puede ser necesario al consultar políticas RLS; si no se usa, se puede retirar en una tarea posterior.
- La comprobación final recorre todas las funciones de `current_schema()`: si en producción existiera alguna función ajena a las migraciones ejecutable por los roles públicos, la 027 fallaría a propósito. Antes de ejecutar el Job conviene confirmar que el asesor solo lista las funciones conocidas.

## Revisión de Claude (2026-12-23) y cambio de enfoque

La primera versión (deepseek) quitaba también el `EXECUTE` de `PUBLIC` con un `ALTER DEFAULT PRIVILEGES` de toda la base. Lo anterior de este log describe esa versión. Se retiró por dos motivos medidos:

- Migraciones simultáneas: 7 de 60 fallaban con «tuple concurrently updated» (0 de 60 en `main`).
- El cambio queda en la base, fuera del esquema: en la base local compartida, las ramas sin la 027 fallaban con «permission denied for function app_study_id».

Ahora la 027 solo cambia los permisos por defecto de su esquema y un test vigila las funciones de cualquier migración desde la 027. Ya no hace falta ningún bloqueo en la migración, y el test de SEC-1 vuelve a ser el de `main`. deepseek se quedó sin créditos durante la corrección; la terminó Claude.

Quien aplicara en local la primera versión debe ejecutar una vez `ALTER DEFAULT PRIVILEGES FOR ROLE rgb GRANT EXECUTE ON FUNCTIONS TO PUBLIC`.

Verificación: 60 de 60 migraciones simultáneas correctas; `pytest backend/tests/shared` 302 passed; `ruff check` y `ruff format` limpios. La suite completa la pasa la CI del PR. La versión anterior dio 5976 passed y 1 failed, `test_the_last_phase_counts_like_any_other`, que también falla en `main` entre las 23:00 y las 24:00 y se arregla en otro PR.
