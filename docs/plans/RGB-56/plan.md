# RGB-56 · Elegir cuenta de Google al entrar

Tarea en Notion: «Elegir cuenta de Google al entrar» (RGB-56, Frontend, E0, P2, S).

## Problema

Tras «Cerrar sesión», en `/login` se pulsa «Entrar con Google» y se llega directo a `/login/mfa`. Google no pregunta nada porque el navegador ya tiene la cuenta abierta y el permiso dado, así que no se ve con qué cuenta se entra ni se puede cambiar. La sesión sí se cierra (`SessionBadge` llama a `signOut`); el segundo factor se pide bien en cada entrada nueva.

## Cambio

Pasar `queryParams: { prompt: "select_account" }` en `signInWithOAuth`. Supabase reenvía `prompt` a Google, que muestra siempre su selector de cuenta. Nada más cambia: ni pantallas propias, ni TOTP, ni permisos, ni back.

## Archivos

- `frontend/components/auth/LoginForm.tsx`: añadir `queryParams` a la llamada.
- `frontend/lib/auth.ts`: ampliar el tipo de `options` de `AuthClient.auth.signInWithOAuth` con `queryParams?: Record<string, string>`.
- `frontend/__tests__/components/auth/LoginForm.test.tsx`: la aserción de la llamada pasa a incluir `queryParams` (cambio justificado: el contrato de la llamada cambia a propósito) y el comentario de contrato de la cabecera.
- Test nuevo (p. ej. `frontend/__tests__/lib/supabase-oauth-url.test.ts`): con el cliente real de Supabase y `skipBrowserRedirect: true`, comprobar que la URL de autorización generada contiene `prompt=select_account` (criterio 2), sin red.

## Criterios de aceptación

1. `signInWithOAuth` se llama con `provider: "google"`, el mismo `redirectTo` y `queryParams: { prompt: "select_account" }`.
2. La URL de autorización del cliente real de Supabase lleva `prompt=select_account`.
3. El resto de la pantalla de entrada no cambia (botón, «Redirigiendo a Google…», errores, avisos de `?error=`).
4. `lint`, `typecheck`, `test` y `build` en verde; pantallazos de `/login` en claro y oscuro en `docs/plans/RGB-56/screenshots/`.

## Flujo

Escritor de tests → Desarrollador → Tester → Juez. PR solo con veredicto aprobado. El selector de Google no se puede capturar (es de Google y necesita una cuenta real): el Tester deja como evidencia la URL de autorización generada.
