# RGB-5 · implementation_log

Rama: `feat/RGB-5-audit`, apilada sobre `feat/RGB-3-multiestudio` (PR #11 abierto al empezar). TDD: tests en rojo por módulos inexistentes, implementación mínima, verde.

## Qué se hizo

- Migración `003_audit.sql`: `audit_events` con estudio, usuario, entidad, id de entidad, acción, versión, valor anterior y nuevo (jsonb), resultado (`ok` o `rechazado`) y fecha; protegida con la plantilla de RGB-3.
- Dominio: `AuditEvent` (valida campos obligatorios y versión ≥ 1) y `Resultado`; puerto `AuditLog`.
- Aplicación: `audit()` construye el evento desde el `RequestContext`.
- Infraestructura: `PostgresAuditLog` escribe con la conexión de la transacción de negocio.

## Decisiones

- **Dos barreras contra la alteración:** `rgb_app` solo tiene `SELECT` e `INSERT` (se revocan `UPDATE`, `DELETE` y `TRUNCATE`), y un disparador a nivel de sentencia rechaza `UPDATE`, `DELETE` y `TRUNCATE` incluso al propietario. A nivel de sentencia para que actúe aunque la RLS deje cero filas visibles.
- **La fecha la fija la base** (`now()`), no el servicio, para que no se pueda falsear desde la aplicación.
- **Rechazos auditables:** `resultado = rechazado` permite registrar intentos de promoción fallidos.
- **Límite conocido:** el propietario de la tabla o un superusuario pueden desactivar el disparador. Frente al superusuario no hay protección dentro de la misma base; frente al propietario, la API deja de conectar como él (ver [Correcciones tras la revisión del Tester](#correcciones-tras-la-revisión-del-tester-fixrgb-5-review)).

## Verificación

- pytest 61 en verde; ruff limpio.
- Mutación: sin el `REVOKE` fallan 2 tests y sin el disparador fallan 3, así que cada barrera está cubierta.

## Correcciones tras la revisión del Tester (fix/RGB-5-review)

Plan: [review-fixes.md](review-fixes.md). Migración nueva `017_audit_hardening.sql`; `003_audit.sql` no se toca porque ya está aplicada en producción.

- **Hallazgo 1 · la fecha la pone siempre la base.** El `DEFAULT now()` de `003` se podía saltar: `rgb_app` insertaba con `created_at = '2000-01-01'`. Ahora un disparador `audit_events_set_created_at` (`BEFORE INSERT FOR EACH ROW`) pisa la fecha con `now()` para cualquier rol, también el propietario. Tests: `TestEventDate` (con `rgb_app` y con el propietario).
- **Hallazgo 2 · la API ya no conecta como propietario.** Corrige el «Límite conocido» de arriba: no solo un superusuario, también el propietario de la tabla puede desactivar o borrar el disparador, y la API conectaba como propietario. Nuevo rol `rgb_api` (`LOGIN`, `NOINHERIT`, sin contraseña, miembro de `rgb_app`) que no es propietario de nada. Sin permisos propios: solo trabaja tras `SET LOCAL ROLE rgb_app`, que ya hace cada transacción de la API. Además tiene `USAGE` sobre el esquema, solo para encontrar las tablas por nombre: sin él, el intento de tocar el disparador falla con «no existe» en vez de con un error de permisos (en producción PUBLIC ya tiene `USAGE` sobre `public`). Tests: `TestApiLoginRole` (atributos del rol, no es propietario, no puede desactivar ni borrar ninguno de los dos disparadores ni con su rol ni con `rgb_app`, registra eventos por el camino normal de la API y no lee nada sin cambiar a `rgb_app`).
- **Resultado:** tests de `test_postgres_audit_log.py` 27 en verde (sin la 017, 9 en rojo); `pytest backend` 3767 en verde (base local propia `rgb_rgb5`, sin esquemas sobrantes de ejecuciones anteriores); `ruff check backend` limpio.

### Pasos manuales pendientes en producción (no hechos)

1. Antes de aplicar la 017, comprobar que `postgres` puede conceder `rgb_app` (en Postgres 16+ hace falta `ADMIN OPTION`): `SELECT admin_option FROM pg_auth_members WHERE roleid = 'rgb_app'::regrole AND member = 'postgres'::regrole;`. Si sale `false` o vacío, la 017 fallará con «permission denied to grant role».
2. Aplicar `017_audit_hardening.sql` con el rol propietario: con el Job `rgb-migrar` o con el MCP de Supabase y registrándola a mano en `schema_migrations`, como en [docs/despliegue.md](../../despliegue.md).
3. Poner contraseña a `rgb_api` a mano (`ALTER ROLE rgb_api PASSWORD '…'`) desde una terminal propia, sin que quede en el historial.
4. Crear un secreto nuevo para la API con la cadena del pooler y el usuario `rgb_api.<ID>`, y apuntar el servicio `rgb-api` a él. `database-url` (propietario) queda para el Job de migraciones y para `bootstrap_member`, `seed_dev` y `seed_demo`, que corren como propietario sin cambiar de rol y fallarían con `rgb_api`.
5. Comprobar una escritura de prueba (`/api/health` no toca la base, así que no basta). Vuelta atrás: apuntar `rgb-api` otra vez al secreto anterior.

### Seguimiento (fuera de alcance, anterior a este cambio)

- Cualquier rol, también `rgb_app`, puede crear tablas temporales. Una tabla temporal llamada `audit_events` tapa la real para el resto de esa conexión: con una inyección de SQL, las inserciones siguientes en esa conexión del pool irían a la temporal y se perderían. Posible arreglo: `REVOKE TEMPORARY ON DATABASE … FROM PUBLIC` (y concederlo solo a quien lo necesite) o limpiar la sesión al devolver la conexión al pool.
