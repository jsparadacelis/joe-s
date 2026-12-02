# RGB-57 · Registro de implementación

Fecha: 2026-12-02. Rama `feat/RGB-57-next-upgrade`. Node 22.11.0 (como CI), npm 10.9.0.

## Versiones

| Paquete | Antes | Después |
| --- | --- | --- |
| `next` | 16.4.2 (`^16.4.2`) | 16.4.6 (`^16.4.6`) |
| `eslint-config-next` | 16.4.2 (`^16.4.2`) | 16.4.6 (`^16.4.6`) |

Paquetes arrastrados en el lockfile (todos a 16.4.6): `@next/env`, `@next/eslint-plugin-next` y los `@next/swc-*` (darwin, linux, win32). Ningún otro paquete cambió. El diff del lockfile es de 50 líneas añadidas y 50 quitadas, solo `version`/`resolved`/`integrity` y las dependencias de `next`.

## Comandos

- `npm install next@16.4.6 eslint-config-next@16.4.6` en `frontend/` (no `npm update`).
- `npm ls next eslint-config-next`: ambos en 16.4.6.
- `npm audit --omit=dev`: `found 0 vulnerabilities` (antes: 7 avisos moderados de `next` <=16.4.4).

## Resultados

- lint: 0 errores, 3 avisos preexistentes (`no-unused-vars` en tests).
- typecheck (`tsc --noEmit`): sin errores.
- tests (jest): 127 suites, 2842 tests, todos en verde.
- build (`next build`, Next.js 16.4.6 Turbopack): exit 0, sin `SecurityFatalError`.

## Desviaciones

- La primera vez se cambió solo `package.json` a `^16.4.6` y `npm install` resolvió `16.5.0` (dentro del rango `^`), lo que el plan excluye. Se descartó ese lockfile y se reinstaló pidiendo `next@16.4.6` explícitamente, con lo que el lockfile queda fijado en 16.4.6 manteniendo el prefijo `^` en `package.json`.
- Con Node 20.12 (local por defecto) `npm install` se quedó colgado muchos minutos; se repitió con Node 22 (`/usr/local/bin`), igual que CI.
- Sin cambios de código ni de tests. Pantallazos pendientes (los genera el Tester).

## Tester

Fecha: 2026-12-03. Node 22.11.0 (`/usr/local/bin`), Chrome del sistema con Playwright (Python), viewport 1280 px.

### Criterios

1. Cumple. El diff de `frontend/package.json` solo cambia `next` y `eslint-config-next` a `^16.4.6`. `npm ci` desde el lockfile instala `next@16.4.6`, `eslint-config-next@16.4.6` y `@next/env@16.4.6` (no 16.5.x). `git status` tras `npm ci`: el lockfile no cambia.
2. Cumple. `npm audit --omit=dev`: `found 0 vulnerabilities`.
3. Cumple. lint: 0 errores y 3 avisos preexistentes; typecheck limpio; jest: 127 suites, 2842 tests en verde; `next build` dos veces seguidas con exit 0 y 0 apariciones de `SecurityFatalError` (una tercera, con variables de modo `supabase`, también exit 0 y sin el error).
4. Cumple. Pantallazos con `next build` + `next start` en modo `dev` (sin API real: `http://localhost:8000` cerrado) y `/login` en modo `supabase` con `https://example.supabase.co` y clave ficticia. Ninguna pantalla muestra página de error de Next (`nextjs-portal` = 0, sin `pageerror`).

### Consola por pantalla

Todos los mensajes de consola son `Failed to load resource: net::ERR_CONNECTION_REFUSED` contra la API cerrada (esperado: las pantallas con datos de la API muestran su error controlado, p. ej. «No se pudo conectar con el servidor» con «Reintentar» en Cartera), salvo un 404 de `/favicon.ico` (el repo no tiene favicon; no está relacionado con Next).

| Pantalla | Estado | Consola |
| --- | --- | --- |
| `/` (redirige a `/portfolio`) | 200 | 2 fallos de conexión a la API (+ 404 de favicon en la primera carga) |
| `/portfolio` | 200, error controlado | 2 fallos de conexión |
| `/projects` | 200 | 1 fallo de conexión |
| `/projects/PRY-EJ-004/phase/2` | 200 | 1 fallo de conexión |
| `/projects/PRY-EJ-004/phase/3` | 200 (vista previa de fase) | 1 fallo de conexión |
| `/projects/PRY-EJ-004/plan-and-timing` | 200 | 1 fallo de conexión |
| `/to-promote` | 200 | 2 fallos de conexión |
| `/settings` | 200 | 4 fallos de conexión |
| `/login` (modo supabase) | 200 | solo el 404 de favicon en la primera carga |

Los `_rsc` de `/projects` que aparecen como `requestfailed` son prefetches abortados al navegar; no producen errores de consola.

### Pantallazos (`docs/plans/RGB-57/screenshots/`, claro y oscuro)

`home-{light,dark}-1280.png`, `portfolio-…`, `projects-…`, `phase2-technical-data-…`, `phase3-viewer-3d-…`, `plan-and-timing-…`, `to-promote-…`, `settings-…`, `login-supabase-…` (todos con sufijo `-1280.png`).

### Comparación con pantallazos previos

`login-dark-1280.png` de RGB-56 frente a `login-supabase-dark-1280.png`: mismo diseño y posiciones; el texto se ve algo más estrecho en el nuevo (diferencia de renderizado de la fuente Inter, probablemente del entorno de captura; el código de fuentes no cambió en esta tarea). No se detectan otras diferencias.

### Limitaciones

- El visor 3D no se pudo ejercitar: `/projects/PRY-EJ-004/phase/3` en modo `dev` muestra la vista previa de fase (formulario deshabilitado), no el visor WebGL.
- Sin API real, no se verificó ninguna pantalla con datos de la API cargados (solo su estado de error).
- No se probó el flujo OAuth real de Google ni el despliegue en Vercel.

## Juez

Fecha: 2026-12-03. Node 22.11.0 (`/usr/local/bin`), npm 10.9.0.

**Veredicto: APROBADO.** Sin bloqueantes.

### Evidencia propia

1. **Versiones.** `git diff main...HEAD -- frontend/package.json`: solo `next` y `eslint-config-next` de `^16.4.2` a `^16.4.6`. El diff de `frontend/package-lock.json` toca solo las entradas `node_modules/next`, `node_modules/eslint-config-next`, `node_modules/@next/env`, `node_modules/@next/eslint-plugin-next` y los ocho `@next/swc-*`, todos a `16.4.6` (además de los rangos del paquete raíz); ningún otro paquete cambia y no aparece ningún 16.5.x. `npm ls`: `next@16.4.6`, `eslint-config-next@16.4.6`, `@next/env@16.4.6`. Cumple el criterio 1.
2. **Auditoría.** `npm audit --omit=dev`: `found 0 vulnerabilities`. Cumple el criterio 2.
3. **Tests y build.** jest: 127 suites, 2842 tests en verde. `next build` (cabecera «Next.js 16.4.6 (Turbopack)»): termina y lista todas las rutas; 0 apariciones de `SecurityFatalError` en la salida. Lint y typecheck los dan en verde Desarrollador y Tester; no los repetí. Cumple el criterio 3.
4. **Pantallazos.** Revisados `login-supabase-light`, `projects-dark`, `plan-and-timing-light`, `phase3-viewer-3d-dark` y `portfolio-light`: maquetación, tokens de color de ambos temas, navegación lateral y estados de error controlados correctos, sin páginas de error de Next. `home-*` y `portfolio-*` son idénticos porque `/` redirige a `/portfolio` (esperado). Cumple el criterio 4.
5. **Cambios de código.** Fuera de `docs/` solo cambian `frontend/package.json` y `frontend/package-lock.json`. Sin código ni tests tocados.

### Lockfile, CI y Vercel

CI (`.github/workflows/ci.yml`) hace `npm ci` en `frontend/` con Node 22, que instala exactamente lo del lockfile (16.4.6) y falla si no cuadra con `package.json`. Vercel (Root Directory `frontend`, sin `vercel.json`) instala con npm respetando el lockfile, que satisface `^16.4.6`, así que no sube a 16.5.x. Mantener `^` es coherente con el resto de dependencias de framework (`react`, `react-dom`); fijar sin `^` solo protegería frente a un `npm update` o una regeneración del lockfile, que ya resolvería 16.5.0 (pasó en el primer intento del Desarrollador). No lo considero bloqueante; queda como seguimiento opcional.

### Texto más estrecho en `/login`

Comparados `RGB-56/screenshots/login-light-1280.png` y `RGB-57/screenshots/login-supabase-light-1280.png`: misma maquetación, mismas posiciones de caja y botón, mismos glifos de Inter; el título y el texto secundario ocupan entre un 1 y un 1,5 % menos de ancho. No es una regresión de la actualización:

- `frontend/app/layout.tsx` carga Inter y Newsreader con `next/font/google` (autoalojadas en el build) y `globals.css` usa `--font-sans: var(--font-inter), system-ui, sans-serif`. Ni el layout ni los estilos cambian en esta rama.
- Las fuentes generadas por el build de 16.4.6 son Inter «Version 4.001» con solo el eje `wght` (comprobado con fontTools en `.next/static/media`), es decir, Inter real y no la fuente de reserva.
- RGB-56 capturó con Chromium de Playwright y RGB-57 con el Chrome del sistema: el rasterizado y el hinting del texto cambian entre navegadores. Ya hay variaciones así entre tareas anteriores (p. ej. `RGB-11/screenshots/project-PRY-EJ-001-plan-and-timing-light.png` muestra un espaciado claramente más ancho que las capturas actuales).

### Riesgo de lo no verificado

- **Visor 3D:** bajo. `three` no cambia, el visor es código de cliente y una versión de parche de Next no toca WebGL. La suite de jest lo cubre con sus tests y el build compila la ruta. Conviene una mirada rápida en la vista previa de Vercel con un proyecto en fase actual 3.
- **Pantallas con datos de la API real:** bajo. Las pantallas renderizan y muestran su error controlado sin API; la obtención de datos (servidor con token desde cookies, cliente con `fetch`) no depende de cambios de esta versión de parche. El riesgo restante está en el `proxy` y la sesión de Supabase, que conviene probar entrando una vez en la vista previa de Vercel antes de mergear o justo después.

### Seguimientos (no bloqueantes)

1. Probar en la vista previa de Vercel: login con Google, Cartera con datos y el visor 3D de un proyecto en fase 3.
2. Opcional: fijar `next` y `eslint-config-next` a `16.4.6` sin `^`, o anotar en `docs/` que no se use `npm update` hasta la tarea de 16.5.
3. Hacer las capturas siempre con el mismo navegador (Chromium de Playwright o Chrome del sistema) para que las comparaciones entre tareas sean fiables.
4. Tarea aparte para Next 16.5.x.
