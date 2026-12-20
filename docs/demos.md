# GIFs de demostración

Un GIF por funcionalidad terminada de RGB Proyectos, grabado **en local** contra el estudio de demostración ficticio (`seed_demo`, RGB-7). Nunca se graba contra staging ni producción, y no hay datos reales de clientes: nombres, correos (`example.com`) y referencias catastrales (`FICT…DEMO…ZZZZ`) son inventados.

Los GIFs no se versionan: se generan en `demo-gifs/` en la raíz del repo (ignorada por git, igual que los vídeos de `demo-gifs/raw/` y los registros de `demo-gifs/logs/`).

## Cómo regenerarlos

```bash
scripts/demo-gifs.sh                 # todo: base de datos, build, grabación y GIFs
scripts/demo-gifs.sh --skip-build    # reutiliza el build de frontend/.next (hecho con la API en :8010)
scripts/demo-gifs.sh --skip-build 05 10   # solo esos recorridos
```

Qué hace el script:

1. Borra y crea la base `rgb_demo` en el Postgres local (por defecto `postgresql://rgb:rgb@localhost:54329/rgb`, el contenedor `staging-db-1`; se cambia con `PG_ADMIN_URL` y `DEMO_DB`), aplica las migraciones y siembra el estudio ficticio. No toca la base `rgb` de los tests.
2. Compila el front con autenticación de desarrollo (`NEXT_PUBLIC_AUTH_MODE=dev`) y lo arranca en `:3010` (`WEB_PORT`).
3. Arranca la API en `:8010` (`API_PORT`) con `AUTH_MODE=dev`, como en el job `e2e` de CI, y graba cada recorrido de `frontend/e2e/demos/NN-*.demo.ts` con Playwright (`frontend/playwright.demos.config.ts`: vídeo a 1280×800, `slowMo` de 350 ms y pausas cortas). Los recorridos se ejecutan en orden y comparten la base: algunos usan lo que escribió uno anterior (por ejemplo, el entregable de la demo 10 aparece en «Documentos afectados» de la 11).
4. Convierte cada vídeo a `demo-gifs/NN-funcionalidad.gif` con ffmpeg (10 fps, 960 px de ancho, `palettegen`/`paletteuse`). Si un GIF pasa de 5 MB, lo repite con menos fps y menos ancho.
5. Al salir para la API y el front que arrancó. La base `rgb_demo` se queda.

Si un recorrido falla, el script lo dice, convierte igualmente el vídeo para revisarlo, guarda el `error-context.md` de Playwright en `demo-gifs/logs/` y termina con error.

Requisitos: Postgres local, el entorno de Python del backend (`.venv-back` en la raíz del checkout principal, o `PYTHON=…`), `frontend/node_modules`, `npx playwright install chromium` y ffmpeg.

`npm run demos` (en `frontend/`) ejecuta los recorridos contra un stack ya arrancado (`DEMO_BASE_URL`, por defecto `http://127.0.0.1:3010`) sin convertir nada. `npm run test:e2e` no los incluye: solo ejecuta `e2e/portfolio.spec.ts`, y los recorridos terminan en `.demo.ts`.

### Personas

Con `AUTH_MODE=dev` la API trabaja con una persona fija por proceso, y las funciones en el proyecto salen de su rol de estudio y sus cualificaciones. Algunas acciones son de una función concreta (aprobar es del líder técnico; emitir, del firmante; promover a partir de la fase 2, del director de proyecto), así que el script reinicia la API con la persona que necesita cada grupo:

| Recorridos | Persona |
| --- | --- |
| 01–09, 13–15, 19 | Socia con cualificación de sponsor (`demo-partner`), como en CI |
| 10 | Líder técnico y firmante habilitado (`demo-technical-lead`) |
| 11, 12, 16, 17, 18 | Directora de proyecto y firmante habilitada (`demo-project-director`) |

## Qué muestra cada GIF

| GIF | Qué se ve |
| --- | --- |
| `01-portfolio.gif` | Cartera: resumen (activos, en riesgo, hitos en 7 días), filtros por semáforo («Plan superado») y por responsable, y entrada a un proyecto desde la tabla. |
| `02-notices.gif` | El contador de avisos en la barra lateral, la pantalla «Avisos» con la pausa vencida de PRY-2026-006 y el salto a su «Plan y tiempos». |
| `03-to-promote.gif` | «Por promover»: entregable de salida, estado, lo que falta y quién promueve; abre una oportunidad lista. |
| `04-new-opportunity.gif` | Alta de una oportunidad ficticia con el formulario y su aparición en la cartera, en fase 0 y sin plan. |
| `05-scoring.gif` | Scoring de PRY-2026-002: siete criterios de 1 a 5, nota y recomendación al momento, y la versión 2 en el historial. |
| `06-promote-opportunity.gif` | Plan propuesto por escala y promoción de PRY-2026-001 a «1 · Inicio» con confirmación; el scoring y el plan quedan congelados. |
| `07-project-sheet.gif` | Ficha de la fase 1 de PRY-2026-003: se rellenan sus bloques, la completitud llega al 100 % y se promueve a «2 · Briefing y concepto» (ficha v1 congelada). |
| `08-plan-and-timing.gif` | «Plan y tiempos» de PRY-2026-008: consumo por fase con semáforo, edición del próximo hito, pausa con motivo y fecha prevista, reanudación e historial. |
| `09-team.gif` | Equipo de PRY-2026-004: asignar «Firmante habilitado» a una persona y quitar una función con confirmación. |
| `10-deliverables.gif` | Entregables de PRY-2026-005: crear uno con su enlace, enviarlo a revisión, aprobarlo y emitir la versión (queda congelado). |
| `11-change-requests.gif` | Registro de cambios de PRY-2026-005: nuevo cambio con impacto, opciones y recomendación; análisis y decisión del promotor con fecha y medio. |
| `12-risks.gif` | Riesgos de PRY-2026-005: registrar un riesgo, proponer otro desde una alerta de los datos técnicos y registrar una decisión. |
| `13-weekly-report.gif` | «Reporte semanal»: hoy solo tiene el estado vacío (aún no hay reportes). |
| `14-settings.gif` | Ajustes: plantilla de semanas por tipología, factores de escala, pesos y umbral del scoring, y la invitación de una persona al equipo del estudio. |
| `15-theme.gif` | El botón de tema de la barra lateral: claro → oscuro, el tema se mantiene al navegar, y vuelta a claro. |
| `16-technical-data.gif` | Datos técnicos de PRY-2026-004 (fase 2): alertas, edición de un dato conservando su origen, marcarlo como verificado y la capacidad recalculada al cambiar la edificabilidad. |
| `17-brief.gif` | Brief de PRY-2026-004: se completa y se registra la aprobación del cliente; promover está bloqueado por la pausa, se reanuda en «Plan y tiempos» y se promueve a Anteproyecto (brief v1 congelado). |
| `18-preliminary-package.gif` | Paquete de anteproyecto de PRY-2026-005: los cuatro puntos obligatorios y la promoción a «4 · Proyecto básico». |
| `19-relief-3d.gif` | Visor «Relieve 3D del terreno»: controles y consulta con la referencia ficticia de la ficha. |

## Lo que no se puede grabar en local

- **Relieve 3D (19):** el relieve necesita una parcela real del Catastro y el modelo del terreno del IGN. Con las referencias ficticias de la demo el servidor responde «No se encontró la parcela en el Catastro», así que el GIF muestra el visor, sus controles y ese aviso, no el terreno en 3D. Usar una referencia real iría contra la regla de no usar datos reales.
- **Volver a consultar los datos técnicos:** también llama al Catastro y a otros servicios con la referencia ficticia; el GIF 16 trabaja con los datos que ya siembra `seed_demo`.
- **Reporte semanal (13):** la pantalla existe pero todavía no tiene contenido; el GIF muestra su estado vacío.
- **Inicio de sesión con Google y segundo factor:** la grabación usa la autenticación de desarrollo, sin pantalla de acceso.
