# Theme toggle · Botón de tema claro/oscuro

Rama `ui/theme-toggle` (desde `origin/main`). No depende de una tarea RGB del Backlog: es una mejora de interfaz pedida directamente.

## Problema

`frontend/app/globals.css` ya define los tokens de los temas «Día» y «Noche», y sigue `prefers-color-scheme` salvo que `<html>` tenga `data-theme="light"` o `data-theme="dark"`. No hay forma de elegir el tema desde la interfaz.

## Cambio

- Un botón al pie de la barra lateral (`frontend/components/layout/Sidebar.tsx`), visible también en móvil cuando el menú está desplegado.
- Icono de luna cuando se ve el tema claro (el clic lleva a oscuro) y de sol cuando se ve el oscuro (el clic lleva a claro), con `lucide-react` y `aria-hidden`.
- Nombre accesible en español: «Cambiar a tema oscuro» / «Cambiar a tema claro». Sin `aria-pressed`: el nombre ya describe la acción.
- Texto visible «Tema oscuro» / «Tema claro» junto al icono, oculto a lectores de pantalla (`aria-hidden`) para que el nombre accesible sea el del `aria-label`.
- Mismo estilo que los enlaces de la barra: `text-side-ink`, `hover:bg-side-active`, foco `outline-focus-on-side`.
- La elección se guarda en `localStorage` con la clave `rgb-theme` y se aplica como `data-theme` en `<html>`.
- Si no hay elección guardada, el tema visible es el del sistema (`matchMedia('(prefers-color-scheme: dark)')`).

## Sin parpadeo

Script en línea en el `<head>` de `frontend/app/layout.tsx`, antes de pintar, que lee `localStorage` y pone `data-theme` si hay una elección válida. `suppressHydrationWarning` en `<html>` para que React acepte el atributo que el script cambió antes de hidratar. Sin valor guardado no se fija `data-theme`: el sistema sigue mandando.

## Lógica pura

`frontend/lib/theme.ts`:

- `THEME_STORAGE_KEY = "rgb-theme"`.
- `nextTheme(current)`: `light` → `dark`, `dark` → `light`.
- `resolveTheme(stored, prefersDark)`: devuelve la elección guardada si es válida; si no, el tema del sistema.

## Archivos

- `frontend/lib/theme.ts`
- `frontend/components/layout/ThemeToggle.tsx`
- `frontend/components/layout/Sidebar.tsx`
- `frontend/app/layout.tsx`
- `frontend/__tests__/lib/theme.test.ts`
- `frontend/__tests__/components/layout/ThemeToggle.test.tsx`
- `docs/plans/theme-toggle/plan.md`
- `docs/plans/theme-toggle/implementation_log.md`
- `docs/plans/theme-toggle/screenshots/`

## Tests (TDD)

1. Lógica pura: clave, alternancia y resolución con y sin elección guardada.
2. Componente en claro: luna, nombre «Cambiar a tema oscuro», sin `aria-pressed`. Un clic deja `data-theme="dark"` y `localStorage["rgb-theme"]="dark"`; pasa a sol y nombre «Cambiar a tema claro».
3. Elección guardada en oscuro: al montar se aplica `data-theme="dark"` y se muestra sol/nombre de tema claro.
4. Sistema en oscuro y sin elección: se muestra sol; el primer clic fija `data-theme="light"` y guarda `light`.
5. Sin violaciones de `jest-axe`.
6. El script inline del layout está en `<head>` y `suppressHydrationWarning` está en `<html>` (test de origen).

## Criterios de aceptación

- El botón está al pie de la barra lateral y se puede usar en escritorio y en el menú desplegable de móvil.
- Cambia el tema visible y persiste la elección.
- Respeta la elección guardada al recargar sin parpadeo.
- Sin elección guardada, respeta el sistema.
- Accesible: nombre en español, icono decorativo, foco visible, sin `aria-pressed`.
- `lint`, `typecheck`, `test` y `build` en verde.
- Pantallazos reales en claro y oscuro en `docs/plans/theme-toggle/screenshots/`.

## Verificación

```bash
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend run test
npm --prefix frontend run build
```
