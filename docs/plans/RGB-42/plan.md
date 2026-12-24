# RGB-42: borrador del reporte semanal con Claude API (backend)

## Objetivo
Una tarea semanal reúne un paquete mínimo de datos de los proyectos en marcha, sin datos personales ni textos
libres, y pide a Claude un borrador de una página **por excepción**: en riesgo, promociones próximas, bloqueos y
pausas. El servidor añade por su cuenta los datos no disponibles. Un dato ausente se dice («no disponible»), nunca se
rellena. Cada ejecución queda registrada: agente, versión de las instrucciones, modelo, entrada y salida.

Fuera de alcance (RGB-43): la vista, la edición, «Marcar como revisado» y el correo.

## Criterios de aceptación
1. Un test prueba que un dato ausente aparece como «no disponible» (en el paquete y en el reporte).
2. Cada ejecución, con éxito o fallida, queda en `ai_runs`.

## Diseño

### Contexto `backend/app/weekly_report/`
- `domain/` (Python puro): `packet.py` (hechos de cada proyecto, secciones que le corresponden, paquete que sale),
  `claims.py` (cifras, fechas y colores de un texto que no están en los datos), `draft.py` (validación de la
  respuesta), `report.py` (reporte y ejecución), `errors.py`, `ports.py`.
- `application/`: `gather_packet.py`, `generate_weekly_report.py`, `read_weekly_reports.py`, `instructions.py`
  (texto versionado).
- `infrastructure/`: `claude_draft_writer.py` (único sitio que importa `anthropic`), `unconfigured_draft_writer.py`,
  `postgres_weekly_reports.py`.
- `run.py`: comando del job. No es una raíz de composición nueva: usa la de `api/dependencies.py`.

### Qué se reutiliza
`PortfolioQueries` (semáforo, pausa, hito), `GetProjectTiming` (desviación), `missing_for` y `assess` (promoción),
`Risk` (tipo, estado, impacto) y `Commitment` (`fulfilled_by`, `can_record_cause`). Se leen a través de puertos
estrechos, solo de lectura, y en una transacción `REPEATABLE READ, READ ONLY`: generar un reporte no puede escribir en
un proyecto.

### Paquete
Entran los proyectos empezados (fase 1 a 7) y no descartados, tengan o no todos sus datos. Por proyecto: código, fase,
semáforo, semanas de retraso, pausa y reanudación prevista, promoción (estado, fase siguiente y etiquetas de catálogo
de lo que falta), riesgos altos y problemas abiertos, fecha del próximo hito, compromisos incumplidos y las secciones
que le corresponden. No salen: nombre, cliente, dirección, referencia catastral, personas, correos, título del hito,
motivos ni descripciones.

| Sección | Condición |
| --- | --- |
| `at_risk` | semáforo ámbar o rojo, retraso acumulado o algún riesgo alto abierto |
| `upcoming_promotions` | promoción en estado «listo» |
| `blockers` | algún problema abierto o compromiso incumplido (semana en curso desde el viernes, o la anterior) |
| `pauses` | proyecto en pausa |

### Validación de la respuesta
Solo códigos del paquete; un proyecto una vez por sección y solo en las que le corresponden; longitudes y número de
elementos acotados; toda cifra, fecha y color de semáforo del texto debe estar en los datos de ese proyecto (en el
resumen, en los totales). Si algo no cuadra, la ejecución falla y no se guarda borrador. Lo que el modelo omite de una
sección no invalida el borrador: el servidor lo lista en `omitted`.

### Flujo y concurrencia
1. Permiso (`Action.MANAGE_WEEKLY_REPORT`, socio y director) y comprobación del borrador existente.
2. Lectura del paquete en una instantánea de solo lectura.
3. Transacción corta: se inserta la ejecución `running`. Un índice único parcial permite una sola por estudio y semana.
4. Llamada a la API **sin transacción abierta**.
5. Transacción corta: se cierra la ejecución, se guarda el borrador y se audita.

Una ejecución `running` de más de 15 minutos (proceso muerto) se cierra como `interrupted` en el siguiente intento.

### Migración 029
`ai_runs` y `weekly_reports` con `protect_study_table`; sin DELETE para `rgb_app`; un disparador impide cambiar una
ejecución terminada y los permisos por columna impiden reescribir su entrada. Ambas entran en la exportación (RGB-44).

### API
| Ruta | Respuesta |
| --- | --- |
| `POST /api/weekly-reports` `{replace?}` | 201 creado, 200 sustituido |
| `GET /api/weekly-reports` | listado, de la más reciente a la más antigua |
| `GET /api/weekly-reports/{week_start}` | reporte con nombres y próximo hito añadidos por el servidor |

Errores `{detail: {code, message}}`: 403 `no_authority`; 404 `report_not_found`; 409 `report_already_exists`,
`report_not_draft`, `generation_in_progress`, `no_active_projects`; 422 `invalid_field`; 502 `draft_rejected`;
503 `ai_not_configured`, `ai_unavailable`.

### Claude
SDK `anthropic` detrás del puerto `DraftWriter`; `claude-opus-5-6` configurable (`WEEKLY_REPORT_MODEL`), pensamiento
adaptativo, `effort: medium`, `max_tokens` 16000, salida con esquema JSON, `fallbacks: "default"`, 90 s y un
reintento.

## Tests
Dominio puro; casos de uso con `create_autospec`; adaptador de Claude con el SDK real sobre un transporte simulado;
Postgres real para RLS, permisos, concurrencia y centinelas de privacidad de punta a punta; rutas; comando.

## Archivos que cambian fuera del contexto
`access/domain/{actions,policy,errors}.py`, `api/{dependencies,main,weekly_report_routes}.py`, `shared/config.py`,
`export/domain/entities.py`, `requirements*.txt`, `docs/{arquitectura,despliegue}.md`.
