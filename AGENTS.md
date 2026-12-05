# Instrucciones para agentes

Este archivo conecta el flujo del repositorio con agentes que leen `AGENTS.md`. Las reglas de producto y desarrollo completas siguen en `CLAUDE.md`; el proceso de equipo está en [`docs/loop-equipo.md`](docs/loop-equipo.md). Léelos antes de trabajar.

## Antes de iniciar una tarea

- Lee `README.md`, `CLAUDE.md`, `docs/estado.md`, el plan relacionado y la skill del área.
- Usa el Backlog de Notion como fuente de verdad de alcance, criterios, tipo, prioridad y dependencias. Comprueba que coincida con el estado del repo y las PRs; no deduzcas estados ni criterios.
- Si una diferencia cambia la tarea, sus dependencias o quién debe actuar, detén esa selección y presenta la discrepancia con evidencia. No cambies estados externos para hacerlos coincidir por conveniencia.
- Trabaja una tarea `RGB-N` por ciclo. Antes de editar, comunica el plan y los archivos previstos, y crea `docs/plans/RGB-N/plan.md`.

## Ejecución

- Sigue `skills/orchestrate-task/SKILL.md`. En una tarea full-stack, fija el contrato antes de separar front y back; aísla los frentes en worktrees solo cuando puedan avanzar de forma independiente.
- Aplica TDD y las reglas de `CLAUDE.md`: tests antes del código de producción, dominio sin dependencias externas, interfaz en español, código en inglés, datos ficticios y registro de auditoría para transiciones.
- Mantén evidencia por criterio de aceptación: test, captura, petición o comprobación manual reproducible. Declara lo que no se pudo verificar.
- El Tester intenta encontrar fallos; el Juez revisa de manera independiente la rama integrada. Máximo tres ciclos de corrección antes de exponer el bloqueo.

## Entrega y sincronización

- No abras PR sin veredicto aprobado. La persona usuaria fusiona PRs con código; no marques una tarea «Hecho» por el solo hecho de que los tests pasen o la PR se fusione.
- Después del merge, actualiza el plan y `docs/estado.md`, y sincroniza Notion con la evidencia real. Si falta permiso para escribir en Notion o GitHub, deja indicada la actualización exacta pendiente; nunca afirmes que se hizo.
- No continúes con otra tarea si depende de una decisión de producto, una dependencia no resuelta o una discrepancia de estado que afecte su alcance.
