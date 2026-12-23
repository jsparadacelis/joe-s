# SEC-2: ninguna función de `public` ejecutable por los roles de la API pública de Supabase

## Problema
Supabase concede por defecto `EXECUTE` a `anon`, `authenticated` y `service_role` en cada función nueva de `public`. La migración 010 hace `REVOKE ALL ... FROM PUBLIC` sobre `resolve_member(text, text)`, pero los permisos directos de esos roles siguen: comprobado en producción el 2026-12-23.

`resolve_member` es `SECURITY DEFINER` y su dueño es `rgb_member_resolver`. Con la clave pública del front cualquiera podía llegar a `/rest/v1/rpc` y:
- saber si un correo es miembro y con qué rol;
- activar una invitación pendiente con un `subject` falso, dejando fuera a la persona invitada.

Las demás funciones auxiliares de `public` también tienen `EXECUTE` para `PUBLIC`/`anon`/`authenticated`/`service_role`, aunque no todas lo necesitan. `app_study_id()` sí lo necesitan las políticas RLS.

## Cambio
Migración nueva `backend/migrations/027_function_grants.sql` (las ya aplicadas no se editan):
1. `resolve_member(text, text)`: revoca `EXECUTE` a `PUBLIC`, `anon`, `authenticated` y `service_role` (estos tres solo si existen, como en la 019) **con los permisos de su dueño** (`rgb_member_resolver`), usando `SET LOCAL ROLE` dentro de un bloque `DO` y `RESET ROLE` al terminar. Así funciona aunque quien migra no sea superusuario y no tenga `grant option` (caso de `postgres` en Supabase). Se mantiene `EXECUTE` para `rgb_app` y para el dueño. La migración termina con una comprobación que lanza una excepción si algún rol de la API o `PUBLIC` conserva `EXECUTE` sobre cualquier función del esquema.
2. Funciones auxiliares de `current_schema()`:
   - revoca `EXECUTE` a `PUBLIC`, `anon`, `authenticated` y `service_role` en `protect_study_table(regclass)`, `tables_without_rls()`, `reject_audit_alteration()`, `reject_alteration()` y `audit_events_set_created_at()`;
   - `app_study_id()`: revoca `EXECUTE` a `PUBLIC`/roles de la API y deja `EXECUTE` explícito para `rgb_app`, `rgb_api` y `rgb_member_resolver`, que son los que pueden necesitarlo en las políticas RLS y en `resolve_member`. Ante la duda de `rgb_api`, se deja concedido (antes lo tenía por `PUBLIC`).
3. `ALTER DEFAULT PRIVILEGES FOR ROLE <quien migra> IN SCHEMA <current_schema()>` para que las funciones futuras no reciban el `EXECUTE` directo que Supabase da a `anon`, `authenticated` y `service_role`. El `EXECUTE` que PostgreSQL da a `PUBLIC` solo se puede quitar para toda la base; no se hace, porque se saldría del esquema (ver el log). En su lugar, **toda migración que cree una función debe hacer `REVOKE ALL ... FROM PUBLIC`** y `GRANT EXECUTE` a `rgb_app` si la API o una política la usan; un test falla si alguna migración desde la 027 no lo cumple.
4. No se tocan permisos de tablas, `search_path` ni `SECURITY DEFINER`.

## Tests
`backend/tests/shared/test_function_grants.py` con Postgres real:
- simula los permisos por defecto de Supabase (`anon`, `authenticated`, `service_role` con `EXECUTE` directo en todas las funciones y `ALTER DEFAULT PRIVILEGES`) antes de aplicar la 027;
- ninguno de esos roles puede ejecutar `resolve_member` (ni tiene el privilegio en el ACL/PUBLIC); `rgb_app` sí y la activación de una invitación sigue funcionando;
- las altas por invitación, la auditoría y los disparadores de inmutabilidad siguen funcionando (los disparadores no necesitan `EXECUTE` de quien inserta);
- las funciones auxiliares quedan sin `EXECUTE` para `PUBLIC`/roles de la API, y `app_study_id()` sigue disponible para `rgb_app`, `rgb_api` y `rgb_member_resolver` con la RLS operativa;
- una función creada después no recibe permisos directos de los roles de la API, ninguna función de las migraciones queda abierta a `PUBLIC` y la migración no toca los permisos por defecto de toda la base;
- se repite con un propietario que **no es superusuario** y sin heredar el rol dueño de `resolve_member`, que es el caso de Supabase: la revocación debe hacerse con `SET LOCAL ROLE rgb_member_resolver`. Los roles globales se crean con el mismo advisory lock que el test de SEC-1 y no se borran, para que otro worker que esté migrando no los pierda a medias.

## Fuera de alcance
- Permisos de tablas/secuencias de `public` (la RLS forzada protege las tablas; va aparte).
- `search_path` sin fijar en funciones.
- Cambiar `resolve_member` o su diseño.

## Despliegue
1. Mergear el PR (sin desplegar en esta tarea).
2. Reconstruir/actualizar el Job `rgb-migrar` desde `main` y ejecutarlo (ver `docs/despliegue.md`). Salida esperada: `Migraciones aplicadas: 027_function_grants.sql`.
3. Comprobar en el asesor de seguridad de Supabase que desaparecen los avisos de `resolve_member` y de las funciones auxiliares expuestas a `anon`/`authenticated` (sin ejecutar desde aquí).
4. Comprobación de solo lectura recomendada tras el Job: `anon`, `authenticated` y `service_role` no tienen `EXECUTE` sobre `resolve_member`; `rgb_app` sí. Entrar con una cuenta activa para confirmar que `resolve_member` sigue funcionando desde la API.

**Vuelta atrás:** si el acceso fallara, `GRANT EXECUTE ON FUNCTION resolve_member(text, text) TO rgb_app` y `GRANT EXECUTE ON FUNCTION app_study_id() TO rgb_app, rgb_api, rgb_member_resolver` (el primero, como `rgb_member_resolver`). No hace falta devolver permisos a `anon` ni a `authenticated`. La migración no cambia datos ni necesita desplegar la API.
