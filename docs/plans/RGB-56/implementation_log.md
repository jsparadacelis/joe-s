# RGB-56: implementation_log

## 2026-12-02

### Tests (Escritor de tests)

- Commit `26436e1`.
- `frontend/__tests__/components/auth/LoginForm.test.tsx`: en rojo hasta que `signInWithOAuth` reciba `queryParams: { prompt: "select_account" }`.
- `frontend/__tests__/lib/supabase-oauth-url.test.ts`: test de integración con la librería, en verde. Usa `AuthClient` de `@supabase/auth-js` (dependencia transitiva) porque `createBrowserClient` falla en Node por falta de WebSocket nativo.

### Implementación (Desarrollador)

- `frontend/components/auth/LoginForm.tsx`: constante `GOOGLE_OAUTH_QUERY_PARAMS = { prompt: "select_account" }` (Google muestra siempre el selector de cuenta) pasada en `options.queryParams`.
- `frontend/lib/auth.ts`: el tipo de `options` de `AuthClient.auth.signInWithOAuth` admite `queryParams?: Record<string, string>`.
- Resultados:
  - `npm --prefix frontend run lint`: 0 errores, 3 avisos preexistentes (`_omit` sin usar).
  - `npm --prefix frontend run typecheck`: sin errores.
  - `npm --prefix frontend test`: 127 suites, 2842 tests en verde.
  - `npm --prefix frontend run build`: compila, tipa y genera las 8 páginas estáticas con todas las rutas; el proceso sale con código 1 por el aviso de seguridad de Next (consulta al registro de npm sin red), igual que sin los cambios.

### Tester

Verificado con el build real (`next build` + `next start -p 3456`) en modo `supabase` con valores ficticios (`NEXT_PUBLIC_AUTH_MODE=supabase`, `NEXT_PUBLIC_SUPABASE_URL=https://example.supabase.co`, `NEXT_PUBLIC_SUPABASE_ANON_KEY=fake-anon-key`) y Playwright (Chromium) con toda la red a Supabase interceptada. Ninguna cuenta ni red real.

- Diff `main...HEAD`: solo `LoginForm.tsx`, `lib/auth.ts`, los dos tests y el log; sin cambios en `package.json`.
- `lint`: 0 errores (3 avisos preexistentes). `typecheck`: limpio. `test`: 127 suites, 2842 tests en verde.
- `build`: compila, tipa y genera las páginas. Causa del código 1, literal: `Error [SecurityFatalError]: Your version of Next.js is affected by a known security vulnerability. ... This command stopped to show the upgrade recommendation. Retry the same command to continue the original task.` (referencia `https://registry.npmjs.org/-/npm/v1/security/advisories/bulk`). No es un fallo del código: es un aviso de Next 16.4.2 que a veces corta la ejecución y, al reintentar, el mismo comando sale con 0 (en esta sesión: con variables ficticias, 0 en dos ejecuciones; sin variables, 1 una vez). Es independiente del cambio (no toca dependencias). No se reprodujo en `main` con un worktree por no duplicar `node_modules`; la causa es la versión de Next, común a ambas ramas. Pendiente aparte: actualizar Next (`next upgrade --agent=security`).
- URL de autorización interceptada al pulsar «Entrar con Google»:
  `https://example.supabase.co/auth/v1/authorize?provider=google&redirect_to=http%3A%2F%2Flocalhost%3A3456%2Fauth%2Fcallback&code_challenge=LF36S5RFPw2j_uhqXYqc6IjlRElfip1pzga01Cy46DY&code_challenge_method=s256&prompt=select_account`
  Lleva `provider=google`, `redirect_to=.../auth/callback` y `prompt=select_account` (el `code_challenge` cambia en cada ejecución).
- Intentos de romperlo:
  - Doble clic (`mouse.dblclick`): una sola petición a `/auth/v1/authorize`.
  - Teclado: Tab enfoca «Entrar con Google», Enter lanza una sola petición con la misma URL.
  - `?error=not_invited` sigue mostrando el aviso («No tienes invitación...»); `?error=bogus` no muestra nada.
  - Con la respuesta simulada 204 (la página no navega) el botón queda `Redirigiendo a Google…`, `disabled` y `aria-busy="true"`.
- No verificable: el selector real de cuentas de Google (requiere cuenta y red reales); la evidencia es la URL generada.
- Pantallazos (`docs/plans/RGB-56/screenshots/`): `login-light-1280.png`, `login-dark-1280.png`, `login-light-mobile-390.png`, `login-dark-mobile-390.png`, `login-error-notice-light-1280.png`, `login-redirecting-light-1280.png`.

### Juez

**Veredicto: APROBADO.** Sin bloqueantes.

Evidencia propia (2026-12-02):

- **Criterio 1.** `frontend/components/auth/LoginForm.tsx` llama a `signInWithOAuth({ provider: "google", options: { redirectTo: callbackUrl, queryParams: GOOGLE_OAUTH_QUERY_PARAMS } })` con `GOOGLE_OAUTH_QUERY_PARAMS = { prompt: "select_account" }`; `redirectTo` no cambia. El tipo `AuthClient` de `frontend/lib/auth.ts` se amplía solo con `queryParams?: Record<string, string>`.
- **Criterio 2.** `__tests__/lib/supabase-oauth-url.test.ts` pasa: la URL de `AuthClient` (auth-js 2.118.0, la misma versión que usa `@supabase/supabase-js` 2.118.0 bajo `@supabase/ssr`) lleva `provider=google`, `prompt=select_account` y `redirect_to` intacto. Lo confirma la URL interceptada por el Tester con el build real.
- **Criterio 3.** El diff de producción son 2 archivos y 9 líneas; ningún texto, estado ni aviso cambia. Los 19 tests de `LoginForm` (pendiente, error, teclado, avisos `?error=`) siguen verdes, y los pantallazos (normal, «Redirigiendo a Google…», aviso `not_invited`, claro/oscuro, 1280/390) se ven como antes.
- **Criterio 4.** `lint`: 0 errores (3 avisos preexistentes). `typecheck`: limpio. `jest`: 127 suites, 2842 tests en verde. `build`: compila y genera las 8 páginas; la primera ejecución salió con 1 por `SecurityFatalError` y el reintento con 0.
- **TDD.** En un worktree temporal de `26436e1`, `LoginForm › starts the Google flow with the callback URL` falla (1 de 19) y en `HEAD` pasa. La aserción no se debilita: sigue `toHaveBeenCalledWith` exacto, ahora con el objeto completo, y lleva un comentario justificando el cambio de contrato. El test de integración nace en verde, como era de esperar al probar la librería y no nuestro código (así consta en su cabecera).
- **Reglas.** Código, tests y comentarios en inglés; la interfaz sigue en español. Solo hay URL y clave ficticias (`example.supabase.co`, `fake-anon-key`, `app.example.test`); ni credenciales ni datos reales. `package.json` no cambia.

Valoraciones:

- **`@supabase/auth-js` sin declarar: aceptable, no bloquea.** Es solo de test, se resuelve de forma determinista (`npm ls`: `supabase-js@2.118.0 → auth-js@2.118.0`, versión exacta fijada) y prueba la misma implementación que usa la app. El riesgo es que una reorganización futura de dependencias la deje fuera de la raíz de `node_modules`.
- **`SecurityFatalError` de Next: no afecta a esta tarea.** Aparece después de compilar y generar todas las páginas, depende de una consulta a npm por la versión de Next (`^16.4.2`) y no del cambio. CI (`npm run build`) podría verlo igual en cualquier rama.

Seguimientos no bloqueantes:

1. En `frontend/__tests__/lib/supabase-oauth-url.test.ts:9`, importar `AuthClient` desde `@supabase/supabase-js` (lo reexporta: `export * from "@supabase/auth-js"`) en lugar de usar la dependencia transitiva, si al cargarlo en Node no se pide WebSocket. Otra opción es declararla en `devDependencies`.
2. Actualizar Next a una versión sin el aviso de seguridad (`next upgrade`) en una tarea aparte, para que `build` no corte de forma intermitente en local ni en CI.
