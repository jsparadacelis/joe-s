# E5 · Registro de implementación: tipo de pendiente en pantalla (front, RGB-28)

Rama `e5/slope-type-sync`, desde `origin/main` (PR #126 incluido). Solo front: sin cambios de
backend, producción, Notion ni Supabase, y sin tocar reglas de producto (qué pendiente cuenta,
cortes, promoción o permisos).

## Qué se hizo

### 1. El tipo de pendiente sigue a la pendiente sin recargar

`TechnicalDataEditor` guarda el dato con `PUT` / `restore` como hasta ahora. Cuando el dato
guardado es `slope` y el servidor ha aceptado el cambio, pide la hoja con `client.load(code)` y
reemplaza **solo** el `slopeType` de la hoja en pantalla. El resto de datos no se sustituye, así
que no se pisan borradores ni cambios pendientes de otras filas. Si esa relectura falla, el
guardado de la pendiente ya está hecho y el tipo se actualizará en la siguiente carga.

La relectura se hace al editar y al restaurar (no al verificar): `runDatum` recibe un indicador
para esas dos operaciones.

### 2. El api de ejemplo imita la regla del servidor

`lib/technical-data-api.ts` aplica `withDerivedSlopeType` al editar o restaurar la pendiente
(cuando el valor cambia) y al refrescar. La regla es la misma del servidor
(`backend/app/shared/domain/slope.py`):

- `< 3` → «Llana (< 3 %)»;
- `3`–`< 10` → «Suave (3–10 %)»;
- `10`–`< 20` → «Moderada (10–20 %)»;
- `20`–`35` → «Pronunciada (20–35 %)» (35 % sigue siendo pronunciada);
- `> 35` → «Muy pronunciada (> 35 %)».

Admite coma decimal, ignora una pendiente vacía y no toca un tipo elegido por una persona
(editado o manual con valor). El tipo derivado queda como dato calculado nuevo: valor y original
pasan a la categoría y la verificación se pierde si el valor cambia. No se cambiaron los cortes.

### 3. «Estimación» del tipo solo si la pendiente también lo es

`isEstimate(definition, datum, slope)` exige ahora que el `slopeType` venga de la fuente
automática **y** que la pendiente vigente también sea estimación. `DatumRow` recibe la pendiente
desde `GroupPanel`; es el cambio mínimo para que la fila del tipo pueda decidirlo.

## Tests (rojo → verde)

Tests escritos antes del código en:

- `frontend/__tests__/lib/technical-data-review-fixes.test.ts`
- `frontend/__tests__/components/project/technical-data/TechnicalDataEditorReviewFixes.test.tsx`
- `frontend/__tests__/lib/technical-data-api.test.ts`

Se comprobó el rojo: fallaban los cortes (`slopeTypeFor` no existía), la estimación dependiente
de la pendiente, la relectura de la hoja con solo `slopeType` y la derivación del api de ejemplo.
Después del código, los tres archivos pasan (79 tests).

También se ajustó el helper de test `frontend/__tests__/helpers/technical-data-fake-api.ts`
para que su api en memoria derive el tipo al cambiar la pendiente, como el servidor.

## Verificación

- `npm run lint`: sin errores (quedan 2 avisos previos de `_omit` en `auth.test.ts`, ajenos).
- `npm run typecheck`: limpio.
- `npm test -- --runInBand`: **153 suites, 3392 tests en verde**.
- Build de producción: `npx next build --webpack` compila y genera las 17 rutas.
  - `npm run build` (Turbopack) falla en este entorno porque `frontend/node_modules` es un
    enlace simbólico a otro worktree fuera de la raíz detectada (`Could not find the Next.js
    package (next/package.json)`). No es un error del código: con webpack, que resuelve el mismo
    `node_modules`, el build termina bien. En CI el `node_modules` es local.
- Pantallazos con el build real (`next start`) y datos ficticios (`PRY-EJ-004`, fase 2): la
  pendiente se edita a 15 y, sin recargar, «Tipo de pendiente» pasa a «Moderada (10–20 %)».
  - [Claro](screenshots/e5-slope-sync-claro.png)
  - [Oscuro](screenshots/e5-slope-sync-oscuro.png)

## Decisiones

- **Relectura y reemplazo mínimo:** devolver el `slopeType` desde `PUT`/`restore` habría cambiado
  el contrato del servidor; recargar la hoja entera habría pisado estado en pantalla. Se relee y
  se aplica solo el dato derivado, como pedía el seguimiento del PR #126.
- **Una sola regla de cortes:** `slopeTypeFor` replica literalmente la del kernel del backend;
  el api de ejemplo la usa para que los `PRY-EJ-*` se comporten como el servidor.
- **La persona manda:** un tipo editado o manual no se recalcula en el api de ejemplo, igual que
  en el dominio del servidor.
- **Sin cambios de producto:** no se tocó qué pendiente cuenta, ni los cortes, ni la promoción,
  ni los permisos.

## Seguimientos

- La relectura de solo `slopeType` no cubre otras cascadas futuras: si el servidor deriva más
  datos al guardar, convendrá un contrato que devuelva los datos afectados.
- El build por defecto con Turbopack sigue dependiendo de que `node_modules` esté dentro de la
  raíz del proyecto; es un tema del entorno de este worktree, no de esta tarea.
