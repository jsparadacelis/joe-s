# RGB-5 · Correcciones tras la revisión del Tester

Tarea de Notion: https://app.notion.com/p/3fd444f747b381cc8db3e4722159dfd6 (comentario con los hallazgos).
Rama: `fix/RGB-5-review`, desde `origin/main`. Base local propia: `rgb_rgb5`.

## Hallazgos

1. **Error (medio):** `rgb_app` puede insertar en `audit_events` con una fecha inventada (`created_at = '2000-01-01'`). La fecha debe ponerla siempre la base.
2. **Hueco (bajo):** el **propietario** de la tabla (no solo un superusuario) puede desactivar o borrar el disparador de inmutabilidad, y la API conecta como propietario (`postgres.<ID>` en Supabase).

## Plan

### 1. La fecha la pone siempre la base

- Migración nueva `017_audit_hardening.sql` (no se toca `003_audit.sql`, ya aplicada en producción).
- Disparador `BEFORE INSERT FOR EACH ROW` en `audit_events` que hace `NEW.created_at := now()`. Actúa con cualquier rol, también con el propietario.
- Test en rojo primero: `test_the_app_role_cannot_choose_the_event_date` en `backend/tests/audit/infrastructure/test_postgres_audit_log.py`.

### 2. Un rol de conexión para la API que no es propietario

- (a) Corregir el límite documentado en `implementation_log.md`: el propietario o un superusuario pueden desactivar el disparador.
- (b) En la misma migración, rol `rgb_api` con `LOGIN`, `NOINHERIT`, sin contraseña y miembro de `rgb_app`. No es propietario de nada: no puede desactivar ni borrar el disparador. Con `NOINHERIT` no tiene permisos hasta hacer `SET LOCAL ROLE rgb_app`, que es lo que ya hace cada transacción de la API.
- Tests en rojo primero: `test_the_api_login_role_cannot_disable_the_audit_trigger` (y que no pueda borrarlo), y que ese rol pueda registrar un evento por el camino normal de la API.
- **Producción no se toca.** Los pasos manuales (poner contraseña al rol, cambiar el secreto `database-url` de la API, dejar las migraciones con el propietario) se documentan en el log.

## Archivos

```
backend/migrations/017_audit_hardening.sql
backend/tests/audit/infrastructure/test_postgres_audit_log.py
docs/plans/RGB-5/review-fixes.md
docs/plans/RGB-5/implementation_log.md
```

## Flujo

Escritor de tests (rojo) → Desarrollador (verde) → Tester (Postgres real, intenta romperlo) → Juez (veredicto). PR solo con veredicto aprobado; sin mergear.
