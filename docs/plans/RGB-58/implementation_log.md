# RGB-58: log de implementación

Rama `feat/RGB-58-mfa-switch`. Un solo frente (ver el [plan](plan.md)).

## Escritor de tests (2026-12-03)

- Commit `b509f34`, escrito antes que el código.
- **Backend, 35 tests nuevos:**
  - `backend/tests/shared/test_config.py` (5): `MFA_REQUIRED` vale `true` por defecto, se lee del entorno, y con un valor vacío o que no sea booleano la API no arranca.
  - `backend/tests/study/application/test_authenticate.py` (10): con `mfa_required=False` el socio entra con cualquier nivel, y el resto de comprobaciones sigue igual (token, correo verificado, invitación, acceso retirado, auditoría de la primera entrada). Con `True` explícito, sigue rechazando.
  - `backend/tests/api/test_mfa_switch_postgres.py` (20): con Postgres real, las dos rutas que construyen `Authenticate` (`/api/projects/{code}` en una sola transacción y `/api/portfolio`), encendido y apagado, también leyendo `MFA_REQUIRED` del entorno.
- **Front, 75 tests nuevos:**
  - `__tests__/lib/auth.test.ts`: `isMfaEnabled`.
  - `__tests__/lib/auth-guard.test.ts`: `decideAccess` con `mfaEnabled`.
  - `__tests__/proxy.test.ts` (nuevo): el proxy con Supabase simulado, encendido y apagado, con la cookie de aviso y con el refresco de cookies.
  - `__tests__/components/auth/AccountMenu.test.tsx` (nuevo): qué hace la cabecera cuando la API responde `mfa_required`, en las dos posiciones.
- En rojo antes del código: 21 de backend (12 fallos y 9 errores, porque `Authenticate` aún no aceptaba `mfa_required`) y 39 de front.

## Desarrollador (2026-12-04)

### Cambios

- `backend/app/shared/config.py`: `mfa_required: bool = True`. Pydantic rechaza un valor vacío o no booleano, así que la API no arranca.
- `backend/app/study/application/authenticate.py`: `Authenticate(..., *, mfa_required=True)`. Con `False` no lanza nunca `MfaRequired`. Las demás comprobaciones no cambian, ni su orden. El dominio (`mfa.py`) no se toca.
- `backend/app/api/dependencies.py`: pasa `settings.mfa_required` en los dos sitios donde se construye `Authenticate` (`authenticate_unit_of_work` y `authenticated_unit`).
- `frontend/lib/auth.ts`: `isMfaEnabled(env?)`, con el mismo estilo que `getAuthMode`. `NEXT_PUBLIC_MFA_REQUIRED` se lee literalmente en `publicEnv()`.
- `frontend/lib/auth-guard.ts`: `decideAccess` acepta `mfaEnabled` (por defecto `true`). Con `false`, ninguna sesión queda pendiente del segundo factor.
- `frontend/proxy.ts`: pasa `mfaEnabled`. Apagado no pide a Supabase el nivel del factor ni lee la cookie de aviso. Siguen igual la comprobación del token y el refresco de cookies.
- `frontend/components/auth/AccountMenu.tsx`: apagado, un `mfa_required` de la API se trata como cualquier otro error. La cuenta se ve sin papel, sin redirigir, sin poner la cookie y sin cerrar la sesión. No borra una cookie antigua: caduca sola en 1 hora y el proxy la ignora.
- `.env.example` y `frontend/.env.example`: las dos variables, comentadas, con `true` y `false` como únicos valores.
- `docs/despliegue.md`: filas en las tablas de Cloud Run y Vercel, más el apartado «6. Quitar o volver a poner el segundo factor (RGB-58)». Incluye los comandos, el orden en cada sentido, qué pasa si se hace al revés, la necesidad de redesplegar el front y el riesgo aceptado.
- `docs/estado.md`: entrada de RGB-58 (en PR, sin desplegar, encendido por defecto).

### Resultados

Backend desde la raíz, con `DATABASE_URL` apuntando al Postgres desechable. Front en `frontend/`, con Node 22.17.

| Comando | Resultado |
| --- | --- |
| `ruff check backend` | `All checks passed!` |
| `pytest backend` (archivos afectados) | 135 en verde |
| `pytest backend` (todo) | 3730 en verde, 9 fallos y 2 errores. 7 son los de `statement_log`, que solo funciona en Linux (5 fallos y 2 errores, ya conocidos). Los otros 4 (`test_row_level_security_is_forced_on_the_table` de las cachés) los causó un esquema de test que dejó una ejecución interrumpida. Borrado ese esquema, `backend/tests/external_data/infrastructure` pasa entero: 266 en verde. |
| `npm run lint` | exit 0: 0 errores y 3 avisos que ya estaban |
| `npm run typecheck` | exit 0 |
| `npx jest` | 129 suites, 2917 tests en verde (2842 de antes + 75 nuevos) |
| `npm run build` | exit 0, sin `SecurityFatalError` |

### Desviaciones

- Ninguna en el código. No se cambió ningún test.
- El Mac se durmió dos veces durante la primera ejecución completa del backend en rojo. Por eso el rojo se comprobó solo con los archivos de test afectados, no con la suite entera.
- Esa ejecución se paró a mano y dejó el esquema `t_9fa13ea0` en el Postgres desechable. Se borró: era de esta tarea y no tenía conexiones.
