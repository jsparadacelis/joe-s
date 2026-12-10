# Contrato · Avisos de pausa vencida (RGB-21)

Única fuente compartida entre el frente back y el frente front. Ningún frente lo cambia por su cuenta.

## `GET /api/notices`

Solo lectura y autenticada, como el resto de `/api`. Devuelve los avisos de la persona que llama, en su estudio.

Respuesta `200`:

```json
{
  "notices": [
    {
      "kind": "pause_overdue",
      "project_code": "PRY-2026-003",
      "project_name": "Vivienda ficticia",
      "phase": 3,
      "reason": "client_wait",
      "expected_resumption": "2026-12-01",
      "days_overdue": 9
    }
  ],
  "count": 1
}
```

- `kind`: hoy siempre `"pause_overdue"` (deja sitio a otros tipos de aviso).
- `reason`: el mismo enumerado de las pausas (`client_wait`, `authority_wait`, `internal_decision`, `other`); el front usa sus etiquetas en español ya existentes.
- `expected_resumption`: fecha ISO `YYYY-MM-DD`; el front la muestra en dd/mm/aaaa.
- `days_overdue`: entero ≥ 1, `hoy − expected_resumption` en días (mismo cálculo que `Pause.days_overdue`).
- Orden: `days_overdue` descendente y, a igualdad, `project_code` ascendente.
- `count` = longitud de `notices`.
- Filtro: solo proyectos cuyo `RESUME` permite a quien llama (director de proyecto asignado a ese proyecto, director o socio). Para el resto, `{"notices": [], "count": 0}`.

Errores: los generales de la API (`401 unauthenticated`), con `{detail:{code,message}}` y el mensaje en español. No hay errores propios.

## Front

- Entrada «Avisos» en `NAV_ITEMS` (ruta `/notices`, icono `Bell` de lucide-react), con contador si `count > 0`; si la petición falla, sin contador y sin romper la barra lateral.
- `/notices`: título «Avisos», lista o tabla con «Proyecto» (enlace a `/projects/{code}/plan-and-timing`), «Motivo», «Reanudación prevista», «Retraso» («9 días», «1 día»). Vacío: «No hay avisos pendientes.» Error: aviso en español con «Reintentar».
- Mientras el back no esté mergeado, el front trabaja con datos de ejemplo detrás de `frontend/lib/notices.ts`.
