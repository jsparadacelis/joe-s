# RGB-9 · implementation_log

Rama: `feat/RGB-9-service-promotion`, desde `main` con RGB-8 mergeada. TDD: tests de dominio, aplicación, Postgres y API en rojo (módulos inexistentes), implementación, verde a la primera.

## Qué se hizo

- Dominio: `has_authority` / `who_can`, `ExitDeliverable.missing()`, errores de negocio con mensajes en español, puertos `LifecycleRepository` y `DeliverableValidator`. `RequestContext` gana `qualifications`; `Proyecto` gana `id`.
- Aplicación: `PromotionService` con `promote`, `hold` y `do_not_pursue`; devuelve una `Transicion`.
- Infraestructura: `PostgresLifecycle` (lee el proyecto con `FOR UPDATE`).
- API: rutas `POST /api/projects/{code}/promote`, `/hold` y `/do-not-pursue`; la dependencia `unit_of_work` abre una transacción por petición.
- Configuración de desarrollo: `DEV_ROL` y `DEV_HABILITACIONES`.
- Test de arquitectura: ningún paquete `ia` o `report` puede importar el ciclo de vida.

## Decisiones

- **Rechazos devueltos, no lanzados.** Si el servicio lanzara, la transacción se deshace y el intento rechazado se perdería de la auditoría. La API responde con el error después de confirmar.
- **Autoridad = rol o habilitación** (propuesta tomada por defecto mientras RGB-4 no existe): `socio_director` y `director_de_proyecto` por rol; `firmante_habilitado`, `direccion_facultativa` y `sponsor` por habilitación del usuario. Cambiar el criterio es tocar `authority.py`.
- **Orden de comprobaciones:** última fase / acción permitida → autoridad → entregable (o motivo). La autoridad va antes que el entregable para no revelar el estado a quien no puede actuar.
- **Rechazos solo en `audit_events`** (`resultado = rechazado`, con el código del error); `promotions` guarda solo acciones efectivas.
- **`do_not_pursue` solo registra la decisión**; qué hace la cartera con una oportunidad descartada es de RGB-16.
- **Validadores por fase:** el mapa `VALIDATORS_BY_PHASE` está vacío; cada tarea de fase registra el suyo. Hoy solo se exigen `complete` y `approved`.
- **Concurrencia:** `FOR UPDATE` serializa promociones simultáneas del mismo proyecto. No hay un test de concurrencia real; la garantía descansa en el bloqueo y en la unicidad `(project, phase, version)`.

## Verificación

- pytest 216 en verde; ruff limpio.
- Mutación: sin comprobar autoridad fallan 6, sin comprobar entregable 5, sin abrir la fase siguiente 3 y sin auditar rechazos 3.
- Probado contra Postgres real: efecto completo de promover, fallo a mitad que deshace todo, rechazos auditados, y que otro estudio no ve ni promueve el proyecto.

## No cubierto

- Lecturas para el front (`listarProyectos`, `obtenerProyecto`, `obtenerEntregable`): no estaban en RGB-9; llegan con la cartera (RGB-11).
- El contexto de desarrollo es ficticio hasta RGB-2.

## Código en inglés (mismo PR)

Por regla del proyecto, todo el backend pasó a inglés: paquetes (`study`, `audit`, `lifecycle`), clases, funciones, tablas y columnas (`studies`, `projects`, `phase_config`, `frozen_versions`, `promotions`, `audit_events`...), rutas (`/api/projects/{code}/promote|hold|do-not-pursue`), claves JSON, valores guardados (`promote`, `hold`, `do_not_pursue`, `rejected`, `green|amber|red`), comentarios, docstrings y tests.

- Se reescribieron en el sitio las migraciones 002 a 004 (`002_multistudy.sql`, `003_audit.sql`, `004_lifecycle.sql`) porque no hay ninguna base desplegada. **Quien tenga una base local debe recrearla:** `docker compose down -v`.
- Siguen en español los textos que ve la persona usuaria: mensajes de error de la API, etiquetas de «quién puede» y de «lo que falta», y los nombres y entregables de las fases (datos del PRD).
- Verificación tras el cambio: pytest 216 en verde, ruff limpio, Postgres recreado desde cero.

## Arreglo de la auditoría en vivo (2026-12-03)

PR #102 (`fix/RGB-9-pausa-retener`), rama desde `main` (que ya incluye RGB-8 mergeada y desplegada).

### Qué se arregló

- **Un proyecto en pausa no se puede promover.** `PromotionService` gana un método público
  `check_promotable(context, code) -> BusinessError | None` que reúne en un solo sitio las
  precondiciones de promoción, en este orden: fase final → autoridad → en pausa. Devuelve el primer
  error sin escribir ni auditar. `promote()` lo reutiliza internamente antes de validar el
  entregable. Los tres casos de uso (`PromoteProjectSheet`, `PromoteBrief`, `StartProject`) llaman a
  `check_promotable` antes de escribir (`finalize_content`, `finalize` o `add`); si da error lo
  rechazan con su `_reject` de siempre, que audita con su propia entidad y no se pierde con el
  rollback de `PromotionRejected`. La ruta `POST /api/projects/{code}/hold` mapea `ProjectPaused` a
  409.
- Se quitó `paused` de los DTOs `SheetProject`, `BriefProject` y `StartableProject` y de sus
  adaptadores de Postgres: esos contextos no necesitan saber de la pausa; la regla vive solo en el
  servicio de lifecycle.
- Un test de arquitectura en `backend/tests/test_architecture.py` impide que los módulos de
  `opportunity` y `briefing` lean `paused` directamente.

### Front

- Se extrajo el componente `HoldControl` (`frontend/components/project/HoldControl.tsx`) con el
  botón «Retener», motivo obligatorio (`<label htmlFor>Motivo</label>`), confirmación, alerta propia
  y `router.refresh()` tras retener con éxito. Lo usan `PromotePanel` y `BriefPromotePanel`; el
  código duplicado de retención (~119 líneas en cada uno) se eliminó.
- `lib/start` gana `holdProject(code, reason)` que llama a `POST /api/projects/{code}/hold`.

### Verificación

- Backend: 3804 tests en verde (1 fallo preexistente en `external_data/relief_cache`, ajeno a RGB-9);
  ruff y `ruff format` limpios.
- Front: 3015 tests en verde (incluidos tests de `holdProject` y de `HoldControl`); typecheck y
  eslint limpios.

### No cubierto (sigue sin arreglar aquí)

- Pantallas de ficha y de brief en producción con un proyecto de demo: pendiente de verificar tras el
  merge, como acordó el revisor.

## Revisión (Claude, 2026-12-06)

Cambios del revisor sobre `36a237f`:

- **Una sola carga del proyecto al promover.** `promote()` cargaba el proyecto y `check_promotable` lo volvía a cargar; el test `test_the_project_is_locked_for_the_whole_operation` se había relajado (`assert_called_with`) para tolerarlo. Se restaura `assert_called_once_with` y la regla pasa a un privado `_promotion_blocker(context, project)` que usan `check_promotable` (carga y comprueba) y `promote` (con el proyecto ya cargado).
- **«Promover» sigue tras retener.** Los paneles sustituían todo su contenido por «Proyecto retenido.» y el botón no volvía hasta recargar (`router.refresh()` no reinicia el estado de cliente). Retener no cambia de fase: se quita el estado `retained` de `PromotePanel` y `BriefPromotePanel`; el aviso lo muestra solo `HoldControl`. Test nuevo en cada panel.
- **Maquetación.** `HoldControl` iba dentro de la fila del botón «Promover» y con marco propio: el formulario de motivo desplazaba la fila. Pasa debajo de la fila, sin marco, con el formulario a todo el ancho.
- Comentarios y docstrings en inglés (`check_promotable`, test de arquitectura, `HoldControl` y su test).

Verificación: ruff y `ruff format --check` limpios; 299 tests de lifecycle, opportunity, briefing y arquitectura en verde; 612 de front de `components/project` y `lib/start`; typecheck y eslint sin avisos nuevos. Build real (`next build`) contra la API local con la demo ficticia (persona «Director»): retener PRY-2026-003 crea la promoción `hold` con su motivo y el evento de auditoría `ok`, y «Promover» sigue visible.

### Pantallazos (`docs/plans/RGB-9/screenshots/`, 1440 px, build real, datos ficticios)

- `ficha-retener-{claro,oscuro}.png`: panel de promoción de la ficha con «Retener».
- `ficha-retener-motivo-vacio-{claro,oscuro}.png`: formulario de retención con el error de motivo vacío.
- `ficha-retenido-{claro,oscuro}.png`: tras retener, aviso «Proyecto retenido.» y «Promover» visible.
