# RGB-8 · implementation_log

Rama: `feat/RGB-8-modelo-ciclo-de-vida`, apilada sobre `feat/RGB-5-audit`. TDD: tests en rojo (módulos y tablas inexistentes), implementación, verde.

## Qué se hizo

- Migración `004_lifecycle.sql`: `phase_config` (8 fases sembradas con los textos del PRD, solo lectura), `projects`, `exit_deliverables`, `frozen_versions`, `promotions` e `internal_milestones`, todas con `study_id` y la plantilla de RGB-3.
- Dominio en `backend/app/lifecycle/domain`: `PHASES`, `Proyecto`, `FrozenVersion` y `Promocion`, con las mismas reglas que la base de datos.
- Un test compara `phase_config` con `PHASES` para que no se desincronicen.

## Reglas y cómo se garantizan

| Regla | Dónde |
| --- | --- |
| Un proyecto solo está en una fase | `current_phase NOT NULL` con FK a `phase_config` |
| «Activo» exige responsable, próximo hito, semáforo y fase | `CHECK activo_exige_datos` y `Proyecto` (error con lo que falta) |
| Versión congelada inmutable | Sin `UPDATE`/`DELETE`/`TRUNCATE` para `rgb_app` y disparador `rechazar_alteracion()` para el propietario |
| Promover va a la fase siguiente; retener y no perseguir exigen motivo; no perseguir solo en la fase 0 | `CHECK accion_coherente` y `Promocion` |
| Aprobado exige completo | `CHECK` en `exit_deliverables` |
| Un hijo no cuelga de un proyecto de otro estudio | FK compuesta `(study_id, project_id)` |

## Decisiones

- **Autoridad como clave** (`socio_director`, `director_de_proyecto`, `firmante_habilitado`, `direccion_facultativa`, `sponsor`), tal como el PRD. No coinciden con los seis `Rol`; el mapeo rol → clave queda para RGB-9 y RGB-4.
- **`promotions` también es solo inserción**, igual que las versiones: es un historial.
- **Una `CHECK` con `to_phase = from_phase + 1` no bastaba:** con `to_phase` nulo evalúa a NULL y pasa; se añadió `to_phase IS NOT NULL` (lo detectó la prueba de mutación).
- **Sin repositorios todavía:** el servicio de promoción (RGB-9) los define con lo que necesite.
- Hitos internos sin catálogo cerrado de tipos: el PRD los lista como ejemplos y no fija un conjunto.

## Verificación

- pytest 147 en verde; ruff limpio. Los tests de esquema tardan ~20 s porque cada uno aplica las migraciones en un esquema propio.
- Mutación: sin la regla de activo fallan 2, sin el disparador 3, sin el `REVOKE` 4, y sin `to_phase IS NOT NULL` 1.

## Seguimiento: «Proyectos activos» (2026-12-05)

La auditoría en vivo del 2026-12-03 marcó la tarea como «no cumple»: la cartera contaba 4 proyectos activos aunque ninguno tenía semáforo ni próximo hito, y también contaba una oportunidad marcada «no perseguir».

- **Una sola regla.** `activation_gaps(current_phase, responsible_id, next_milestone, traffic_light)` en `lifecycle/domain/project.py` devuelve lo que falta («fase iniciada», «responsable», «próximo hito», «semáforo»). `Project.missing_for_activation()` y `portfolio.is_active` delegan en ella; la fase 0 es una oportunidad —incluidas las descartadas— y nunca puede estar activa.
- **Base de datos.** La migración `018_active_requires_started_phase.sql` recrea el CHECK `active_requires_data` con `current_phase > 0` (sin editar la `004`) y se niega a aplicarse si ya hay una fila activa en fase 0.
- **API y front.** `GET /api/portfolio` devuelve `active` por proyecto y `summarizePortfolio` cuenta ese campo en vez de `rows.length`. Mientras la API vieja siga desplegada, el front usa el recuento anterior si el campo falta (`project.active ?? true`).
- Tests nuevos: fase 0 en el dominio de ciclo de vida, CHECK con Postgres real, arquitectura (la cartera reutiliza `activation_gaps` sin duplicar la comparación), mapeo y resumen del front. Los `TestIsActive` de la cartera siguen sin cambios.
- Verificación completa: 2919 tests de back (883 saltados; con Postgres real, los 883 de integración también) y 3004 de front; typecheck, eslint y ruff limpios.

**Para tener en cuenta:** ningún caso de uso escribe todavía responsable, próximo hito ni semáforo (`seed_demo._track` solo lo hace con la demo). Fuera de la demo, «Proyectos activos» marcará 0 en producción; es correcto según el PRD.
