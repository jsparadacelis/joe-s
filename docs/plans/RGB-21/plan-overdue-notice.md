# RGB-21 · Aviso de pausa vencida en la app

Última pieza de RGB-21 («Aviso al director de proyecto si se pasa la fecha prevista»). Decisión de la persona usuaria (2026-12-10): **aviso dentro de la app**, calculado por el servidor al leer, sin tareas programadas ni correo. El correo llegará con RGB-50 cuando haya proveedor.

Orquestación: Claude (deepseek sin créditos). Frente back y frente front en paralelo contra [contract-overdue-notice.md](contract-overdue-notice.md); después Integrador y Juez.

## Qué se ve

- Una entrada «Avisos» en la barra lateral, con un contador de avisos pendientes (como el de «Por promover»).
- La página `/notices` lista cada pausa vencida: proyecto (enlace a «Plan y tiempos»), motivo, fecha prevista de reanudación (dd/mm/aaaa) y días de retraso, con la más vencida primero. Sin avisos: «No hay avisos pendientes.»
- El aviso dura mientras la pausa siga abierta y vencida; desaparece al reanudar o al mover la fecha prevista. Por eso es «diario»: cada día que pasa sube el retraso, sin guardar nada.

## Quién lo ve

Quien puede reanudar ese proyecto (la misma regla que `Action.RESUME` en `access`): el director de proyecto asignado a ese proyecto, y dirección (director y socio) del estudio. El resto no ve el aviso; el contador es 0 para ellos. Los rechazos no aplican: es solo lectura.

## Reglas

- Vencida: pausa abierta (`resumed_on IS NULL`) con `expected_resumption < hoy` (mismo `overdue` de `Pause` y mismo «hoy» que la cartera, `clock_day`, en UTC).
- Solo lectura, sin auditoría (no cambia nada); ninguna acción de IA; RLS por estudio.
- Proyectos descartados o en fase 0 no pueden estar en pausa (ya lo impide `PauseService`).

## Archivos (orientativo)

**Back** (`backend/app/timing`)
- `application/overdue_notices.py`: caso de uso `OverdueNotices` (lista las pausas abiertas vencidas del estudio y filtra por `decide(context, Action.RESUME, …)`), con puertos simulados por `create_autospec` en los tests.
- `domain/ports.py`: lectura de pausas abiertas con el proyecto (código, nombre, fase).
- `infrastructure/postgres_pauses.py`: la consulta, con test contra Postgres real (incluida la RLS).
- `api/notice_routes.py` + registro en `api/main.py` y la dependencia en `api/dependencies.py`.

**Front**
- `frontend/lib/notices.ts` (cliente y tipos), `frontend/lib/nav.ts` (entrada «Avisos»), `frontend/components/layout/NoticeCountBadge.tsx` (como `ReadyCountBadge`), `frontend/app/notices/page.tsx`.
- Tests en `frontend/__tests__/` y pantallazos claro y oscuro en `docs/plans/RGB-21/screenshots/notice-*`.

## Verificación

- Back: tests de dominio y caso de uso, test de infraestructura con Postgres real (RLS y filtro por autoridad), y test de la ruta.
- Front: tests de la página, el contador y la navegación; build real con la API local y datos ficticios (un proyecto con la pausa vencida, otro con la pausa en plazo y otro sin pausa); pantallazos.
- Integrador: de punta a punta con la API local. Juez: criterios, contrato y reglas de `CLAUDE.md`.
- Producción: revisión con Claude in Chrome tras desplegar. RGB-21 pasa a «Hecho» si todo va bien.
