# Contrato · `GET /api/projects/{code}/timing` (RGB-23 B)

Solo lectura. Mismos permisos de lectura que `GET /api/projects/{code}/pauses`; aislado por estudio (RLS).

## 200

```json
{
  "code": "PRY-2026-005",
  "current_phase": 3,
  "phases": [
    {"phase": 1, "planned_weeks": 2, "active_weeks": 2.1, "paused_weeks": 0.0},
    {"phase": 2, "planned_weeks": 3, "active_weeks": 3.0, "paused_weeks": 1.0},
    {"phase": 3, "planned_weeks": 6, "active_weeks": 1.4, "paused_weeks": 0.0},
    {"phase": 4, "planned_weeks": 8, "active_weeks": 0.0, "paused_weeks": 0.0},
    {"phase": 5, "planned_weeks": 9, "active_weeks": 0.0, "paused_weeks": 0.0},
    {"phase": 6, "planned_weeks": 40, "active_weeks": 0.0, "paused_weeks": 0.0},
    {"phase": 7, "planned_weeks": 5, "active_weeks": 0.0, "paused_weeks": 0.0}
  ],
  "pauses": [
    {"from": "2026-11-02", "to": "2026-11-09", "phase": 2, "reason": "client_wait", "weeks": 1.0}
  ],
  "active_pause": null,
  "total_active_weeks": 6.5,
  "total_planned_weeks": 73,
  "total_paused_weeks": 1.0,
  "calendar_weeks": 7.5,
  "deviation_weeks": 0.4
}
```

- `phases`: siempre 7, fases 1 a 7 en orden. Semanas con un decimal (`to_weeks`), como número JSON.
- `pauses`: historial completo, de la más reciente a la más antigua; la pausa en curso va con `"to": null`.
- `active_pause`: `{"from", "reason", "expected_resumption"}` o `null`.
- `reason`: los valores del back (`client_wait`, `authority_wait`, `internal_decision`, `other`); el front los traduce a los suyos.
- `deviation_weeks`: positivo = retraso.
- **Invariante:** `phases[current_phase-1].active_weeks` y `planned_weeks` son los mismos que `phase_weeks.active` y `phase_weeks.planned` de esa fila en `GET /api/portfolio` el mismo día.

## Errores (`{"detail": {"code", "message"}}`, mensaje en español)

- 404 `project_not_found`: no existe en el estudio de quien pregunta.
- 404 `timing_not_available`: oportunidad (fase 0) o proyecto sin plan confirmado. El front lo trata como «sin plan».
