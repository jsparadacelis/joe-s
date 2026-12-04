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

## Tester (2026-12-04)

Todo en local, con commit `d098dc0`. Nada externo: ni Supabase, ni Vercel, ni Cloud Run, ni producción. Datos ficticios (`@example.com`).

**Montaje.**

- Base propia `tester58` en `rgb58-pg`, migrada con `python -m backend.app.shared.migrate` y borrada al acabar.
- Estudio ficticio con cuatro miembros: socia activa (`ana.socia@`), socia invitada (`bea.invitada@`), socia retirada (`cris.retirada@`) y arquitecto activo (`dani.arquitecto@`). También un proyecto `T-58`.
- Un servidor Supabase falso, local y escrito para la prueba. Sirve `/auth/v1/.well-known/jwks.json` con una clave ES256 propia, `/auth/v1/user` (con o sin factor TOTP verificado), `/factors`, `/challenge` y `/logout`.
- Tokens firmados con esa clave. Cookies `sb-localhost-auth-token` en el formato de `@supabase/ssr` (`base64-…`).
- API real con `uvicorn` (`AUTH_MODE=supabase`).
- Front real con `next build` + `next start`, probado con `curl` (proxy) y con Playwright (Chromium 104 de `ms-playwright`, `playwright-core` fuera del repo).

### Criterios

| # | Resultado | Evidencia |
| --- | --- | --- |
| 1 | Cumple | Con la API apagada, la socia con aal1 recibe 200 en `/api/me`, `/api/portfolio` y `/api/projects/T-58`. En el navegador, con el front apagado, `/` lleva a `/portfolio`. La cabecera muestra `ana.socia@example.com · Socio`. |
| 2 | Cumple | La socia con aal1 y un TOTP verificado (que Supabase marca como `nextLevel: aal2`) entra en `/` y en `/portfolio` sin pasar por `/login/mfa`. |
| 3 | Cumple | Front apagado: `/login/mfa` lleva a `/` y de ahí a `/portfolio`, también con la cookie `rgb-mfa-required=1`. Sin sesión lleva a `/login`. |
| 4 | Cumple | Con la API apagada siguen saliendo `email_not_verified`, `not_invited` y `member_revoked` (403), en las tres rutas. En el navegador, la no invitada y la retirada acaban en `/login?error=…`, con la sesión cerrada (`POST /logout`). Un token firmado con una clave ajena va a `/login`. |
| 5 | Cumple | Encendido, todo va como hoy. Socia con aal1: 403 `mfa_required`. Socia con aal2: 200. Arquitecto con aal1: 200. En el front, la socia sin factor acaba en `/login/mfa` («Activa el doble factor») y queda puesta la cookie de aviso. Con TOTP va directa a `/login/mfa` («Introduce tu código»). Los tests ya existentes no cambian: el diff solo añade líneas, salvo un `import`. |
| 6 | Cumple | Sin `MFA_REQUIRED`, la API responde igual que con `true`. Sin `NEXT_PUBLIC_MFA_REQUIRED`, el front se comporta como encendido. |
| 7 | Cumple | `docs/despliegue.md` (apartado 6 y tablas) y `docs/estado.md` explican cómo apagarlo y encenderlo, en qué orden y qué pasa si se hace al revés. Lo descrito coincide con lo observado (ver «Orden equivocado»). |

### API: `MFA_REQUIRED`

Resultados en `/api/me`, `/api/portfolio` y `/api/projects/T-58` (las tres coinciden siempre):

| Valor | Arranca | Socia aal1 | Socia aal2 | Correo sin verificar / no invitada / retirada | Arquitecto aal1 | Invitada aal1 (primer acceso) |
| --- | --- | --- | --- | --- | --- | --- |
| sin poner | sí | 403 `mfa_required` | 200 | 403 con su código | 200 | 403 `mfa_required`; sigue `invited`, sin auditoría |
| `true` | sí | 403 `mfa_required` | 200 | igual | 200 | igual que sin poner |
| `false` | sí | 200 | 200 | igual | 200 | 200; pasa a `active` con su `user_id` y deja un evento `member/activate` (`invited` → `active`) |
| vacía | **no** (`bool_parsing`) | – | – | – | – | – |
| `maybe` | **no** (`bool_parsing`) | – | – | – | – | – |

Además:

- `FALSE`, `0`, `off` y `no` **arrancan y apagan** el segundo factor. Pydantic los acepta como booleanos.
- `" false "` (con espacios) **no arranca**.

### Front: el proxy (`curl` contra `next start`)

Con el build apagado (`NEXT_PUBLIC_MFA_REQUIRED=false`), toda sesión válida entra:

- `/` → `/portfolio`.
- `/portfolio` → 200.
- `/login` y `/login/mfa` → `/`.

Vale para la socia con aal1 (sin factor, con TOTP, con la cookie de aviso, o con TOTP y la cookie), la socia con aal2 y el arquitecto. Sin sesión, todo va a `/login`.

- El valor queda fijado en el build: arrancar ese build con `NEXT_PUBLIC_MFA_REQUIRED=true` en el entorno no cambia nada.
- En los chunks del build aparece `NEXT_PUBLIC_MFA_REQUIRED:"false"`.

Con el build por defecto (sin variable), se comporta igual que antes. Con TOTP o con la cookie de aviso, `/` y `/portfolio` van a `/login/mfa`, y `/login/mfa` y `/login` responden 200.

### Orden equivocado

- **Front apagado y API encendida** (pasa al hacer cualquiera de los dos cambios en el orden contrario al documentado):
  - La socia con aal1 ve `/portfolio` con `ana.socia@example.com · Sin rol` y el aviso «Tu rol exige verificación en dos pasos. Actívala e inicia sesión de nuevo.».
  - No hay bucle: se quedó en `/portfolio` 6 s, sin más navegaciones.
  - No pone la cookie de aviso y no cierra la sesión (no hubo `POST /logout`).
  - `/login/mfa` lleva a la app.
  - El arquitecto entra normal.
- **Front encendido y API apagada** (el paso intermedio en el orden correcto):
  - La socia sin factor entra (`Socio`).
  - Con TOTP, o con la cookie de aviso, sigue yendo a `/login/mfa`.
  - Coincide con lo que dice `despliegue.md`.

### `NEXT_PUBLIC_MFA_REQUIRED=maybe`

- `next build` sale con 0: el build **no falla**.
- Al arrancar, **todas** las páginas que pasan por el proxy responden 500, también `/login`. En el registro del servidor queda `Error: NEXT_PUBLIC_MFA_REQUIRED must be "true" or "false" (got "maybe").`.
- Es decir, falla en cada petición y deja el front caído entero. Es el mismo comportamiento que ya tiene `NEXT_PUBLIC_AUTH_MODE` con un valor no válido.

### Intentos de romperlo y observaciones (ninguna bloquea los criterios)

1. **Un valor mal escrito en Vercel no se detecta al desplegar** (`frontend/lib/auth.ts:32-37`, llamado desde `frontend/proxy.ts:29`).
   - Reproducción: `NEXT_PUBLIC_MFA_REQUIRED=maybe npm run build && npm start`. El build pasa y cada petición da 500.
   - Lo mismo ocurre con `FALSE` o `0`.
   - El plan lo pide así («lanza un error»), pero el fallo aparece al servir, no en el build. Propuesta: validarlo también en `next.config.ts` para que el build falle.
2. **La API y el front aceptan valores distintos** (`backend/app/shared/config.py:29` frente a `frontend/lib/auth.ts:32`):
   - La API acepta `0`, `off`, `no` y `FALSE` como apagado, y rechaza `" false "` y el valor vacío.
   - El front acepta `" false "` y el vacío (cuenta como `true`), y falla con `0`, `off`, `no` y `FALSE`.
   - Si se pone `0` en los dos lados, la API se apaga y el front da 500 en todo.
   - La documentación solo habla de `true` y `false`, así que siguiéndola no pasa.
3. Apagado, la cookie de aviso antigua se queda (no se borra), pero el proxy la ignora. Comprobado con `rgb-mfa-required=1` en `/login/mfa` y en `/`.
4. Apagado, el proxy sigue verificando la firma del token (`getClaims`): un token firmado con otra clave y el mismo `kid` lleva a `/login`.
5. Solo hay un sitio que exija el segundo factor en la API (`authenticate.py:56`), y llega a él desde las dos construcciones de `Authenticate` (`dependencies.py:144` y `:248`). Lo confirman `/api/portfolio` y `/api/projects/T-58` con el servidor real.

### Comprobaciones completas

| Comando | Resultado |
| --- | --- |
| `ruff check backend` | `All checks passed!` |
| `pytest backend` (contra `rgb58-pg`, sin esquemas `t_*` previos) | 3734 en verde, 5 fallos y 2 errores. Son los 7 conocidos de `statement_log` en Mac: `NotSupportedError: currently only supported on Linux` y `PoolTimeout` en `test_request_round_trips_postgres.py`, `test_db.py::TestPoolCheck` y `test_postgres_members.py::…single_round_trip`. Los 4 tests de RLS de cachés pasan. No queda ningún esquema `t_*`. |
| `npm run lint` | exit 0: 0 errores y 3 avisos que ya estaban |
| `npm run typecheck` | exit 0 |
| `npx jest` | 129 suites, 2917 tests en verde |
| `npm run build` | exit 0 con `false`, sin variable y con `maybe` |

### Pantallazos (`screenshots/`, 1280 px, datos ficticios)

- `mfa-off-partner-aal1-app-light-1280.png`, `mfa-off-partner-aal1-app-dark-1280.png`: apagado, la socia con aal1 y sin factor entra en la cartera. Cabecera: `ana.socia@example.com · Socio`.
- `mfa-off-login-mfa-redirects-to-app-light-1280.png`, `mfa-off-login-mfa-redirects-to-app-dark-1280.png`: apagado, la socia con TOTP y la cookie `rgb-mfa-required=1` abre `/login/mfa` y acaba en `/portfolio`.
- `mfa-on-partner-aal1-login-mfa-enroll-light-1280.png`, `mfa-on-partner-aal1-login-mfa-enroll-dark-1280.png`: por defecto, la misma socia sin factor acaba en `/login/mfa`, en «Activa el doble factor», como hoy. El QR es un dibujo ficticio y la clave es `FICTICIA2345TESTER58`.
- `mfa-on-partner-totp-login-mfa-code-light-1280.png`, `mfa-on-partner-totp-login-mfa-code-dark-1280.png`: por defecto, la socia con TOTP ve «Introduce tu código».
- `mfa-wrong-order-front-off-api-on-light-1280.png`: front apagado con la API encendida. Cuenta «Sin rol» y aviso de la API, sin bucle ni cierre de sesión.

### Lo que no se pudo verificar

- El criterio 8, en producción con una cuenta real de socio (queda fuera de este PR).
- Supabase real: el `nextLevel` lo calcula `@supabase/auth-js` 2.118.0 con los factores de la sesión guardada en la cookie, y aquí esa cookie la fabrica el Tester. El inicio con Google y el canje del código en `/auth/callback` no se ejercitaron.
- Escribir y validar un código TOTP real.
- Vercel y Cloud Run: que cambiar las variables y redesplegar haga efecto. Solo se comprobó que el valor se incrusta en el build.

## Juez (2026-12-04)

**Veredicto: APROBADO.** Revisado `git diff 6dfa4dc..b3eafe9` entero, con comprobaciones propias en local (nada externo).

### Comprobaciones propias

| Comando | Resultado |
| --- | --- |
| `ruff check backend` | `All checks passed!` |
| `pytest` de `test_config.py`, `test_authenticate.py` y `backend/tests/api` (contra `rgb58-pg`) | 832 en verde, 1 fallo y 2 errores: los conocidos de `statement_log` en Mac (`test_request_round_trips_postgres.py`, `NotSupportedError: currently only supported on Linux`) |
| `npm run lint` | exit 0: 0 errores y 3 avisos que ya estaban en `main` |
| `npm run typecheck` | exit 0 |
| `npx jest` | 129 suites, 2917 tests en verde |
| Rojo en `b509f34` (solo tests, worktree temporal ya borrado) | Front: 39 fallos, todos de los casos «apagado» (`decideAccess`, `proxy`, `AccountMenu`) y de `isMfaEnabled`. Backend: 12 fallos y 9 errores en los tests nuevos. Los casos «encendido» ya pasaban: describen el comportamiento de hoy. |
| Mutación: `mfa_required=True` fijo en cada uno de los dos `Authenticate` de `dependencies.py` | Cada mutación tumba 3 tests de `test_mfa_switch_postgres.py`, justo los de su ruta (`/api/portfolio` para `authenticate_unit_of_work`, `/api/projects/P-1` para `authenticated_unit`). Los dos sitios están cubiertos. |

### Criterios

| # | Resultado | Evidencia propia |
| --- | --- | --- |
| 1 | Cumple | `authenticate.py:56` solo añade `self._mfa_required and` delante de la condición; `decideAccess` con `mfaEnabled: false` no deja ninguna sesión pendiente; tests de las dos rutas con Postgres real y pantallazo `mfa-off-partner-aal1-app-*`. |
| 2 | Cumple | El proxy apagado no consulta `getAuthenticatorAssuranceLevel`, así que `nextLevel: aal2` no cuenta; test `proxy · switched off` con «an enrolled factor». |
| 3 | Cumple | Apagado, `/login/mfa` → `/` con y sin la cookie (`proxy.test.ts`, `auth-guard.test.ts`); sin sesión → `/login`. |
| 4 | Cumple | El orden de `admit` no cambia (invitación, revocado, luego segundo factor); `check_token` (firma y correo verificado) no se toca. Tests de unidad y de Postgres para `not_invited`, `member_revoked`, `email_not_verified` y token inválido con el interruptor apagado. En el front sigue la verificación del token con `getClaims`. |
| 5 | Cumple | `git diff 6dfa4dc..HEAD -- '*test*'` solo quita una línea: el `import` de `auth.test.ts`, ampliado con `isMfaEnabled`. Ninguna aserción existente cambia. Con el valor por defecto, `session` del proxy se construye con los mismos valores que antes. |
| 6 | Cumple | `Settings.mfa_required = True`; `isMfaEnabled` sin variable o vacía → `true`; `decideAccess` con `mfaEnabled = true` por defecto; `Authenticate(..., mfa_required=True)` por defecto. |
| 7 | Cumple | `docs/despliegue.md` (tablas y apartado 6) y `docs/estado.md` explican cómo quitarlo, cómo volver a ponerlo, el orden y qué pasa al revés. La combinación intermedia descrita (front encendido, API apagada) coincide con el código: el proxy solo manda a `/login/mfa` por `nextLevel` o por la cookie, y la cookie solo se pone si la API responde `mfa_required`. |

### Corrección del cambio

- Encendido no cambia nada: mismo orden de llamadas a Supabase en el proxy, mismos valores de `aal`/`nextAal`, misma rama de `AccountMenu` (la condición nueva solo se evalúa con destino `/login/mfa` y llama a `isMfaEnabled()`).
- Apagado no salta otra comprobación: en la API el interruptor solo está en la condición del segundo factor; no hay otro punto que exija `aal2` (ni en el código ni en las migraciones). En el front solo se anula `pending`; la falta de sesión sigue llevando a `/login`.
- `AccountMenu` es el único sitio del front que redirige a `/login/mfa` por una respuesta de la API; las páginas del servidor muestran el mensaje de la API (pantallazo `mfa-wrong-order-…`), así que no hay bucle con el orden equivocado.
- Sin código muerto: la pantalla `/login/mfa` y `MfaPanel` siguen vivas para cuando se encienda, que es lo pedido.
- DDD: `study/domain` no se toca; el caso de uso recibe un `bool` y no lee el entorno; la lectura está en `Settings` y se pasa en la raíz de composición.
- Reglas: código, comentarios y tests en inglés; ningún texto nuevo de interfaz; datos `@example.com` y `(sample)`; sin credenciales en el diff.
- Pantallazos: los 9 existen, corresponden a los casos descritos en el log y solo llevan datos ficticios (`ana.socia@example.com`, «Vivienda ficticia T-58», clave `FICTICIA2345TESTER58`). Los dos oscuros de «apagado» son idénticos byte a byte; es lo esperado, porque los dos acaban en la misma cartera con la misma persona.

### Observaciones del Tester

1. **Valor inválido de `NEXT_PUBLIC_MFA_REQUIRED` → 500 en todo el front: seguimiento, no bloqueante.** El plan pide exactamente eso («lanza un error»), es el mismo comportamiento que `NEXT_PUBLIC_AUTH_MODE` desde RGB-2b, falla cerrado (nunca deja entrar a nadie de más) y se ve en la primera visita tras el despliegue, que se revierte en Vercel. Lo que falta es que falle en el build, y eso conviene hacerlo para las dos variables a la vez en una tarea aparte.
2. **La API y el front no aceptan los mismos valores: seguimiento, no bloqueante.** Ninguna discrepancia deja un lado apagado en silencio mientras el otro cree lo contrario: todo valor que el front no entiende da 500, y todo valor que la API no entiende impide arrancar la revisión nueva (Cloud Run sigue sirviendo la anterior). La documentación y los `.env.example` solo nombran `true` y `false`, y con esos dos valores los dos lados coinciden. El caso `0` en ambos lados deja la API apagada y el front caído: ruidoso, sin riesgo de acceso, y fuera de lo documentado.

### Seguimientos (no bloquean)

- Validar `NEXT_PUBLIC_AUTH_MODE` y `NEXT_PUBLIC_MFA_REQUIRED` en `frontend/next.config.ts` (llamar a `getAuthMode()` e `isMfaEnabled()` al cargar la configuración) para que un valor inválido rompa el build en vez de servir 500.
- Igualar los valores aceptados: en `backend/app/shared/config.py:29`, un validador `mode="before"` que solo admita `true`/`false` (sin distinguir mayúsculas y quitando espacios), y el mismo criterio en `frontend/lib/auth.ts:33`.
- Criterio 8: probar en producción con una cuenta de socio tras desplegar, en el orden del apartado 6.

## Segunda revisión del Juez (2026-12-04)

Veredicto: **aprobado**, sin bloqueantes. Comprobado en Linux con Postgres: `pytest backend` 3741 en verde, jest 2917 en verde, lint, typecheck y build (también con `NEXT_PUBLIC_MFA_REQUIRED=false`) correctos. No queda ningún otro camino que exija el segundo factor: ni RLS, ni `/auth/callback`, ni páginas de servidor.

Ajustes tras la revisión:

- `MFA_REQUIRED` en la API ahora solo acepta `true` o `false` (con espacios alrededor), igual que `NEXT_PUBLIC_MFA_REQUIRED` en el front. Antes aceptaba `0`, `off` o `FALSE`: con esos valores la API se apagaba y el front entero daba 500. Test en rojo primero (`backend/tests/shared/test_config.py`).
- `docs/despliegue.md` (paso 5 de Google) menciona el interruptor.

Quedan como seguimientos menores:

- Validar las variables `NEXT_PUBLIC_*` en `next.config.ts` para que un valor inválido rompa el build.
- Leer `isMfaEnabled()` fuera del `catch` de `AccountMenu`.

En los dos casos, hoy un valor inválido hace fallar el front sin dejar entrar a nadie.
