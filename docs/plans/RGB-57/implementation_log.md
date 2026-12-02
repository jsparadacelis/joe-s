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
