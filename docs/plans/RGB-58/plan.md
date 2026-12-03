# RGB-58 · Quitar de momento la doble autenticación (TOTP)

Tarea en Notion: «Quitar de momento la doble autenticación (TOTP)» (RGB-58, Full-stack, E0, P1, S). Depende de RGB-53.

## Problema

El socio entra con Google y después mete un código TOTP. De momento se quiere entrar solo con Google. Es temporal: tiene que poder volver a activarse sin rehacer el trabajo.

**Riesgo aceptado:** mientras esté apagado, quien entre en la cuenta de Google de un socio tiene todos sus permisos en la app.

## Cambio

Un interruptor en cada lado, **encendido por defecto**:

| Lado | Variable | Valor para quitar el TOTP |
| --- | --- | --- |
| API (Cloud Run) | `MFA_REQUIRED` | `false` |
| Front (Vercel, se fija en el build) | `NEXT_PUBLIC_MFA_REQUIRED` | `false` |

Fusionar el PR no quita nada por sí solo: hay que poner las dos variables y desplegar.

## Contrato

### API

- `Settings.mfa_required: bool = True` (`backend/app/shared/config.py`). Un valor que no sea booleano no arranca.
- `Authenticate(verifier, resolver, audit_log, *, mfa_required: bool = True)`. Con `False` no lanza nunca `MfaRequired`; el resto de comprobaciones no cambia, ni su orden.
- `api/dependencies.py` pasa `settings.mfa_required` en **los dos sitios** donde se construye `Authenticate`: `authenticate_unit_of_work` y `authenticated_unit` (la lectura de `GET /api/projects/{code}`, RGB-55).
- El dominio (`study/domain/mfa.py`) no cambia y no lee el entorno. `403 mfa_required` sigue existiendo con el interruptor encendido.

### Front

- `isMfaEnabled(env?): boolean` en `lib/auth.ts`, con el mismo estilo que `getAuthMode`: sin variable, vacía o `"true"` → `true`; `"false"` → `false` (con espacios alrededor también); cualquier otro valor lanza un error que nombra `NEXT_PUBLIC_MFA_REQUIRED`. La variable se lee literalmente en `publicEnv()`, porque Next solo incrusta así las `NEXT_PUBLIC_*`.
- `decideAccess({ mode, pathname, session, mfaEnabled })`: `mfaEnabled` es opcional y vale `true` por defecto. Con `false` ninguna sesión está pendiente de segundo factor: ni por `nextAal: "aal2"` (TOTP ya configurado o cookie), ni por el papel. `/login/mfa` con sesión lleva a `/` y sin sesión a `/login`.
- `proxy.ts` pasa `mfaEnabled: isMfaEnabled()`. Con `false` no hace falta consultar el nivel de Supabase.
- `AccountMenu.tsx`: con el interruptor apagado, si la API responde `mfa_required` (la API aún no está apagada), no pone la cookie ni va a `/login/mfa`, porque el proxy devolvería a `/` y se entraría en bucle. Se queda como cualquier otro error: cuenta visible sin papel. No cierra la sesión.

## Archivos

- API: `backend/app/shared/config.py`, `backend/app/study/application/authenticate.py`, `backend/app/api/dependencies.py`.
- Front: `frontend/lib/auth.ts`, `frontend/lib/auth-guard.ts`, `frontend/proxy.ts`, `frontend/components/auth/AccountMenu.tsx`.
- `.env.example`, `frontend/.env.example`, `docs/despliegue.md`, `docs/estado.md`.
- No se borra nada: pantalla, tests y factores de Supabase se quedan.

## Orden de despliegue

- **Quitarlo:** primero la API, después el front.
- **Volver a ponerlo:** primero el front, después la API.

## Criterios de aceptación

1. Apagado: un socio sin TOTP entra solo con Google.
2. Apagado: un socio con TOTP ya configurado entra sin meter el código.
3. Apagado: `/login/mfa` lleva a la app, aunque quede la cookie `rgb-mfa-required`.
4. Apagado: sigue sin entrar quien no está invitado, no tiene el correo verificado o tiene el acceso retirado.
5. Encendido: todo funciona como hoy, con los tests actuales en verde y sin cambiar sus aserciones.
6. Sin la variable, el TOTP está encendido.
7. `docs/despliegue.md` y `docs/estado.md` explican cómo apagarlo, encenderlo y en qué orden.
8. Probado en producción con una cuenta de socio (solo después de desplegar; queda fuera de este PR).

## Flujo

Escritor de tests → Desarrollador → Tester → Juez, en una sola rama. La skill `orchestrate-task` pide dos frentes y un Integrador para Full-stack; aquí son unas pocas líneas por lado, así que se usa un solo frente con el contrato de arriba. PR solo con veredicto aprobado.
