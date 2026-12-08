# SEC-1: log

## 2026-12-08
- Asesor de seguridad leído con el MCP de Supabase: 1 ERROR, 8 WARN. Este cambio cubre solo el ERROR.
- Comprobado en producción (consulta de solo lectura con `SET LOCAL ROLE anon` y `ROLLBACK`): `anon` ve 18 filas y tiene `INSERT`/`DELETE`.
- Rojo: `test_schema_migrations_protected.py`, 7 fallos (el rol `anon` alcanza la tabla; sin RLS).
- Verde: migración `019_schema_migrations_rls.sql`.
- Suite completa en local (entorno de `requirements-dev.txt`): 3854 passed. Una primera ejecución con el Python del sistema dio ~200 fallos ajenos al cambio (`pyjwt` antiguo sin criptografía).
- PR #107: checks `backend`, `front` y `Vercel` en verde; mergeada el 2026-12-08.
- Pendiente: ejecutar el Job `rgb-migrar` y volver a leer el asesor.
- Tarea aparte en Notion para acelerar la suite de integración (~15 min).
