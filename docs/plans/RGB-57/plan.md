# RGB-57 · Actualizar Next.js a 16.4.6

Tarea en Notion: «Actualizar Next.js a 16.4.6 (avisos de seguridad)» (RGB-57, Frontend, E0, P1, S).

## Problema

`next@16.4.2` está afectado por 7 avisos moderados de `npm audit` (rango `<=16.4.4`): fugas y envenenamiento de caché con `use cache`, bypass del rechazo de SVG en la optimización de imágenes, cookie HttpOnly expuesta en rutas Edge y respuestas reenviadas en despliegues propios. Además `next build` se corta a veces con `SecurityFatalError` (visto en RGB-56). En producción el riesgo real es bajo (no usamos `use cache` ni Edge, y Vercel gestiona las imágenes), pero hay que quitarlo.

## Cambio

- `next` y `eslint-config-next` a `16.4.6` en `frontend/package.json` (manteniendo el estilo `^`) y `frontend/package-lock.json` regenerado con `npm install`.
- Sin cambios de código salvo que la versión los exija (se documentan en el log).
- `16.5.0` queda fuera: es una versión menor y merece su propia tarea.

## Archivos

- `frontend/package.json`, `frontend/package-lock.json`.
- `docs/plans/RGB-57/` (plan, log, pantallazos), `docs/estado.md`.

## Tests

Es una actualización de dependencia sin comportamiento nuevo, así que no hay test nuevo que escribir antes: la red de seguridad es la suite existente (2842 tests de front) más la verificación con el build real. Por eso no interviene el Escritor de tests; sí Desarrollador, Tester y Juez.

## Criterios de aceptación

1. `next` y `eslint-config-next` en 16.4.6 en `package.json` y `package-lock.json`.
2. `npm audit --omit=dev` sin avisos de `next`.
3. lint, typecheck, test y build en verde; el build ya no muestra `SecurityFatalError`.
4. Pantallazos de las pantallas principales con el build real (claro y oscuro) sin regresiones visibles.
