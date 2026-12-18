# SEC-1: `schema_migrations` fuera del alcance de la API pública de Supabase

## Problema
El asesor de seguridad de Supabase marca un ERROR (lint 0013, `rls_disabled_in_public`): `public.schema_migrations` no tiene RLS. Supabase publica toda tabla de `public` en `/rest/v1` y da a `anon` y `authenticated` todos los permisos por defecto. Comprobado en producción el 2026-12-08: como `anon` se leen las 18 filas y hay permiso de `INSERT` y `DELETE`.

Con la clave pública (va en el JS del front) cualquiera podía:
- borrar filas: el siguiente despliegue volvería a ejecutar esas migraciones;
- insertar nombres falsos (p. ej. `019_…sql`): el despliegue se saltaría esa migración sin avisar;
- leer el historial del esquema.

No expone datos de clientes: las tablas de negocio tienen RLS forzada.

## Cambio
`backend/migrations/019_schema_migrations_rls.sql`:
- `ENABLE ROW LEVEL SECURITY` sin políticas: nadie ve filas salvo el propietario. No se fuerza (`FORCE`) para no bloquear al migrador, que conecta como propietario (`database-url`).
- `REVOKE ALL` a `PUBLIC`, `anon` y `authenticated` (estos dos solo si existen: en local y CI no).

`tables_without_rls()` sigue excluyendo `schema_migrations` a propósito: no lleva `study_id` ni política.

## Tests
`backend/tests/shared/test_schema_migrations_protected.py`: con los permisos por defecto de Supabase simulados, `anon` y `authenticated` no pueden `SELECT`, `INSERT` ni `DELETE`; la tabla tiene RLS; el propietario sigue migrando.

## Fuera de alcance (resto del informe del asesor, 2026-12-08)
- `resolve_member` ejecutable por `anon` y `authenticated` (SECURITY DEFINER).
- Permisos por defecto de `anon`/`authenticated` en todas las tablas, funciones y secuencias de `public`.
- `search_path` sin fijar en 6 funciones.
- Protección de contraseñas filtradas (ajuste del panel; el login es solo Google).

## Despliegue
Ejecutar el Job `rgb-migrar` (ver `docs/despliegue.md`) y comprobar que el asesor ya no muestra el error.
