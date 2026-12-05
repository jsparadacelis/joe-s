# Equipo y loop de desarrollo

## Objetivo

Entregar una tarea del backlog de principio a fin con trazabilidad entre Notion, el código, las pruebas, la PR y el estado del producto. El equipo trabaja en ciclos pequeños: una tarea `RGB-N`, una rama y una decisión de aceptación cada vez.

## Equipo por capacidades

No hace falta mantener siete agentes activos en cada tarea. El orquestador convoca solo los roles que el alcance necesita.

| Rol | Responsabilidad | No puede hacer |
| --- | --- | --- |
| Analista de producto y roadmap | Lee la tarea de Notion, criterios, dependencias y decisiones; contrasta el roadmap con el estado observado del repo. | Inventar criterios o cambiar prioridades/estados para ocultar diferencias. |
| Orquestador / líder técnico | Elige una tarea elegible, explica el plan y archivos, crea el plan y contrato, asigna frentes, integra resultados y mantiene informada a la persona usuaria. | Aprobar producto ambiguo ni declarar terminada una tarea sin evidencia. |
| Implementador de back y/o front | Define y ejecuta primero las pruebas; implementa el alcance en el área asignada y reporta cambios, resultados y límites. | Cambiar por su cuenta el alcance o el contrato compartido. |
| Integrador | Combina los frentes, sustituye adaptadores de ejemplo cuando corresponde y verifica el sistema unido contra el contrato. | Resolver una discrepancia cambiando silenciosamente el comportamiento esperado. |
| Tester / QA | Recorre cada criterio y busca errores, permisos indebidos, estados límite y regresiones; produce evidencia reproducible. | Ser la única persona que juzga su propia implementación. |
| Juez independiente | Revisa la rama integrada contra criterios, seguridad, arquitectura y evidencia; emite aprobado o rechazado con correcciones concretas. | Fusionar una PR de código o convertir «En revisión» en «Hecho». |
| Responsable de entrega y sincronización | Prepara la PR y, tras el merge, actualiza `docs/estado.md`, plan/log y Notion a «En revisión», con enlaces y evidencia. | Afirmar una actualización externa que no pudo realizar. |

En tareas pequeñas, el orquestador puede cubrir análisis y entrega. El autor no cubre el rol de Juez. Para tareas front/back independientes, se usan worktrees separados y el contrato acordado por el orquestador.

## Ciclo de una tarea

1. **Elegir y validar.** Consultar Notion y confirmar criterios, tipo, dependencias, prioridad y estado. Contrastar con `docs/estado.md`, planes, rama principal y PRs. Si la discrepancia afecta la elegibilidad o el alcance, resolverla primero.
2. **Planificar.** Crear `docs/plans/RGB-N/plan.md`; para full-stack, añadir `contract.md`. Comunicar el objetivo, los archivos previstos, los riesgos y cómo se probará.
3. **Implementar.** Escribir una prueba que falle por el comportamiento ausente, implementar hasta que pase y refactorizar. Separar back y front solo con contratos claros y trabajo realmente independiente.
4. **Integrar.** Ejecutar los controles del front y back, comprobar el contrato en ambos lados y recorrer el flujo integrado. En cambios de interfaz, guardar capturas claras/oscuras cuando aplique, siempre con datos ficticios.
5. **Probar y juzgar.** El Tester relaciona cada criterio con evidencia. El Juez revisa la rama integrada y deja un veredicto. Hasta tres vueltas de corrección; luego se informa el bloqueo para una decisión humana.
6. **Entregar.** Abrir la PR solo con veredicto aprobado. Una persona fusiona la PR de código y revisa el resultado. La tarea queda «En revisión» hasta la validación humana; solo esa revisión la mueve a «Hecho».
7. **Sincronizar y aprender.** Después del merge, actualizar plan/log, `docs/estado.md` y Notion con la misma descripción y enlaces. Registrar bloqueos, defectos escapados y duración del ciclo; ajustar el proceso solo a partir de evidencia.

## Tablero de control del loop

Cada ciclo conserva una ficha breve en `implementation_log.md`:

- Tarea y criterios aceptados, con su evidencia.
- PR/commit y resultado de CI.
- Qué se probó manualmente y qué quedó sin verificar.
- Veredicto, vueltas de corrección y bloqueos.
- Estado sincronizado en repo y Notion, o actualización externa pendiente por permisos.

El equipo observa cuatro señales: tiempo de ciclo, vueltas de corrección, defectos encontrados después de «aprobado» y diferencias entre Notion y el repo. No se optimiza la velocidad a costa de los criterios, la seguridad o la aprobación humana.

## Resultado del primer paso: conciliar estados (2026-12-03)

- El repo ya describe buena parte de este proceso en `CLAUDE.md` y `skills/orchestrate-task/SKILL.md`; esta propuesta lo conserva y añade la conciliación explícita de fuentes como puerta del ciclo.
- Añadí un `AGENTS.md` en la raíz como entrada para agentes compatibles; remite a las reglas completas de `CLAUDE.md` y a este protocolo para evitar dos especificaciones de producto.
- RGB-12 estaba «En curso» en Notion, aunque PR #72 estaba mergeada y aprobada por el Juez. Pasó a «En revisión» y su criterio del contador quedó marcado con evidencia; sigue pendiente la validación humana.
- La conciliación actual deja 56 tareas: 34 «En revisión», 5 «Hecho», 3 «En curso» (RGB-11, RGB-54 y RGB-69) y 14 «Backlog».
- El segundo paso de la ruta también quedó realizado: RGB-51b se enlazó a RGB-51; RGB-53b a RGB-48; RGB-53 y RGB-56 a RGB-2. Se registraron tareas propias RGB-54, RGB-55, RGB-57 y la extensión de unidad autenticada de Notion (orden 58, ID interno 56), dependiente de RGB-55. El repo reserva el alias RGB-58 para el interruptor TOTP de PR #86; mantener la colisión documentada hasta acordar una convención única.
- RGB-11 ya tiene `GET /api/portfolio` desde RGB-13/PR #34 y la pantalla lee la API. Marqué en Notion el criterio de navegación, actualicé sus dependencias (RGB-6/8/13/17/21) y documenté las carencias restantes: fuente de hitos, semáforo, responsable, bloqueo, semanas de fase y fecha de edición de ficha.
- Las notas de `docs/plans/RGB-11/` ya distinguen el análisis de octubre de la implementación vigente. No se modificó código de producto ni se ejecutaron pruebas: el contrato todavía depende de decisiones de producto.

## Fase previa: seguridad y recuperación

Antes de retomar el paso 3 de la ruta:

- **Seguridad de aplicación:** Vercel ejecutará las funciones en París (`cdg1`), una región europea disponible en cualquier plan; se añaden cabeceras globales. La opción de Madrid (`mad1`) no aparece en la [lista oficial de regiones](https://vercel.com/docs/regions) y el failover no queda configurado sin confirmar plan/capacidad de la cuenta; Vercel documenta el failover por separado en su [configuración de regiones](https://vercel.com/docs/functions/configuring-functions/region).
- **Documentación de API:** `/docs`, `/redoc` y `/openapi.json` quedan desactivados cuando `ENVIRONMENT=production`; el control se basa en `Settings` para conservar `create_app` y su configuración de pruebas.
- **CI:** la suite backend ya ejecuta la comprobación de RLS. El job E2E levanta PostgreSQL, aplica migraciones, siembra datos ficticios y recorre la cartera con Chromium. `front` depende de E2E y falla explícitamente si ese job no termina en verde, para que el check `front` ya requerido por la rama principal bloquee el merge. La prueba E2E local con API ficticia pasa; el job real de GitHub aún debe ejecutarse.
- **RGB-69 · Copias y restauración (En curso):** se adelantó la planificación. La implementación debe guardar copias diarias con 30 días de retención dentro de la UE y probar una restauración completa en un entorno europeo aislado. No copiar volcados de producción a runners de GitHub.
- **RGB-54 · Retirada de us-central1:** continúa condicionada a comprobar 24 horas sin tráfico, referencias activas y vuelta atrás; no ejecutar la eliminación mientras falte esa evidencia.

Al cerrar esta fase, continúa la ruta numerada del 2 al 10 que sigue.

## Ruta: nueve pasos después de la conciliación

2. **Mapa Notion ↔ repo ↔ PR — completado.** Los seguimientos quedaron enlazados a tareas padre o con registro propio; la ruta auditable está en Notion y en la cabecera de `docs/estado.md`.
3. **Fijar el contrato de RGB-11.** Se aplicó la propuesta basada en fuentes existentes: fases 0–6; descarte aprobado excluido; ficha de fase 1 para hito, responsable y fecha; semáforo desde el reloj de fase; `unknown` y `null` ante falta de datos. Pausas cuentan en el total, aparecen por separado y no suman «En riesgo» aunque el consumo subyacente alcance ámbar. Contrato en `docs/plans/RGB-11/contract.md`.
4. **Completar RGB-11 como primer ciclo full-stack.** Backend y frontend implementados en `codex/loop-equipo`; 22 pruebas focalizadas PostgreSQL/RLS, 156 unitarias seleccionadas, typecheck, lint, Ruff, formato y Playwright con API/PostgreSQL reales aprobados. Hay captura de «Sin fecha»; el Juez independiente aprobó el código y la evidencia local. Falta CI Linux real, por lo que Notion sigue «En curso».
5. **Revisar RGB-12 y cerrar sus decisiones de producto.** La implementación está en «En revisión»; validar el contador y decidir con RGB si «no perseguir» debe contar como listo y cómo mostrar fase 7. Solo la persona revisora cambia a «Hecho».
6. **Cerrar el seguimiento operativo RGB-54.** Verificar sesión real y tráfico de ambas regiones; retirar `us-central1` solo con evidencia de 24 h sin tráfico y registrar la comprobación. Revisar también el riesgo de ubicación `iad1` de las funciones de Vercel antes de declarar resuelta la residencia de datos.
7. **Extender la unidad autenticada (Notion · orden 58, ID interno 56) y sincronizar la arquitectura.** Esperar el cierre/revisión humana del piloto RGB-55 (Notion lo mantiene «En revisión»). Después, inventariar y ordenar las rutas pendientes; migrar las acordadas con pruebas reales de PostgreSQL, preservando autorización, RLS, auditoría y errores. Medir viajes/latencia antes y después por endpoint; alinear PRD, arquitectura y guías con la evidencia. Esta tarea todavía no recibe alias `RGB-58` en el repo porque ese nombre ya identifica el interruptor TOTP de PR #86.
8. **Ejecutar E7 · Trabajo del proyecto por dependencias.** Priorizar entregables y permisos; seguir con cambios, riesgos/decisiones, tareas semanales y responsabilidades. Cada módulo termina con criterios, pruebas, auditoría y revisión humana.
9. **Ejecutar E8 · Reporte semanal.** Generar una propuesta trazable a datos del proyecto, con límites explícitos y errores recuperables. IA solo propone; una persona revisa y decide el envío.
10. **Completar E9 y hacer el piloto.** Cubrir E2E de Oportunidad → Anteproyecto, exportación y restauración de copias; luego probar dos proyectos ficticios o autorizados en el entorno acordado, fijar línea base y registrar defectos, duración y decisiones para la siguiente iteración.

La ruta no autoriza escrituras directas en producción ni elimina infraestructura hasta tener la comprobación indicada. No usa datos reales de clientes, no da a la IA autoridad para cambiar estados y no fusiona PRs de código sin revisión humana.
