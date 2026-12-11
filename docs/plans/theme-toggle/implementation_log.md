# Theme toggle · log de implementación

Rama `ui/theme-toggle`, creada desde `origin/main`. No hay tarea RGB asociada: la mejora se pidió directamente. Plan en [plan.md](plan.md).

## Escritor de tests (2026-12-11)

- Tests escritos antes del código, en dos archivos:
  - `frontend/__tests__/lib/theme.test.ts` (4): clave `rgb-theme`, alternancia `light`/`dark`, prioridad de la elección guardada y caída al sistema cuando no hay una elección válida.
  - `frontend/__tests__/components/layout/ThemeToggle.test.tsx` (6): luna y nombre «Cambiar a tema oscuro» sin `aria-pressed`; clic que deja `data-theme="dark"` y `localStorage["rgb-theme"]="dark"` y cambia a sol/nombre de tema claro; elección guardada en oscuro al montar; sistema en oscuro sin elección que pasa a claro en el primer clic; `jest-axe`; y comprobación de origen del script inline y de `suppressHydrationWarning` en el layout raíz.
- **Rojo comprobado:** `npm --prefix frontend run test -- __tests__/lib/theme.test.ts __tests__/components/layout/ThemeToggle.test.tsx --runInBand` falló porque aún no existían `@/lib/theme` ni `@/components/layout/ThemeToggle` (`Could not locate module`).
- Al ejecutar la suite completa aparecieron dos tests existentes que había que actualizar por el nuevo control, no debilitar:
  - `a11y-i18n.test.tsx` comprobaba el literal `<html lang="es"` en una sola línea; se mantuvo el layout en una línea para no tocar la aserción.
  - `keyboard-focus.test.tsx` recorría el orden de tabulación y esperaba que el último enlace de la barra llevase directamente a «Menú». El botón de tema añade un paso de tabulación al pie de la barra: se añadió la comprobación de que el foco llega a «Cambiar a tema oscuro» antes de «Menú». No se quitó ninguna comprobación.

## Desarrollador (2026-12-11)

### Cambios

- `frontend/lib/theme.ts`: lógica pura y sin dependencias del DOM.
  - `THEME_STORAGE_KEY = "rgb-theme"`.
  - `Theme = "light" | "dark"` e `isTheme`.
  - `nextTheme(current)`: alterna.
  - `resolveTheme(stored, prefersDark)`: elección válida primero; si no, sistema.
- `frontend/components/layout/ThemeToggle.tsx`: componente cliente.
  - `useSyncExternalStore` lee el tema visible (`data-theme`, luego `localStorage`, luego `matchMedia`) y escucha cambios de `localStorage` y de la preferencia del sistema. Se eligió frente a `useState` + `useEffect` porque la regla `react-hooks/set-state-in-effect` de ESLint rechaza llamar a `setState` de forma síncrona dentro de un efecto.
  - Al pulsar: calcula el contrario con `nextTheme`, escribe `data-theme` en `<html>`, guarda en `localStorage` (con `try/catch` por si el modo privado rechaza la escritura) y avisa al componente con un evento propio (el evento `storage` no se dispara en la misma ventana).
  - Icono `Moon` en claro y `Sun` en oscuro, decorativo (`aria-hidden`). Texto visible «Tema oscuro» / «Tema claro» también `aria-hidden`; el nombre accesible sale del `aria-label` «Cambiar a tema oscuro» / «Cambiar a tema claro». Sin `aria-pressed`.
  - Estilo de enlace de la barra: `text-side-ink`, `hover:bg-side-active`, foco `outline-focus-on-side`.
  - Un `useEffect` que solo escribe el atributo (sin estado) restaura la elección guardada tras el remontaje de Strict Mode en desarrollo.
- `frontend/components/layout/Sidebar.tsx`: `ThemeToggle` al pie, en un contenedor `mt-auto`; en móvil aparece al final del menú desplegado.
- `frontend/app/layout.tsx`: script inline en `<head>` que lee `localStorage` y aplica `data-theme` antes del primer pintado, y `suppressHydrationWarning` en `<html>`. Sin elección guardada no se fija el atributo: el sistema sigue decidiendo.
- Sin cambios en el backend ni en los tokens de `globals.css`.

### Decisiones

- El nombre accesible describe la acción, no el estado actual; por eso no se usa `aria-pressed`.
- No se fija `data-theme` al montar si no hay elección guardada, para que el tema siga a `prefers-color-scheme` y reaccione a sus cambios.
- La clave se repite en el script inline (el script no puede importar módulos). El test de origen y el test de `THEME_STORAGE_KEY` protegen la pareja.

## Verificación (2026-12-11)

| Comando | Resultado |
| --- | --- |
| `npm --prefix frontend run lint` | exit 0; 0 errores y 2 avisos preexistentes en `__tests__/lib/auth.test.ts` |
| `npm --prefix frontend run typecheck` | exit 0 |
| `npm --prefix frontend run test -- __tests__/lib/theme.test.ts __tests__/components/layout/ThemeToggle.test.tsx --runInBand` | 2 suites, 10 tests en verde |
| `npm --prefix frontend run test -- __tests__/a11y-i18n.test.tsx __tests__/keyboard-focus.test.tsx --runInBand` | 2 suites, 48 tests en verde tras actualizar el orden de tabulación |
| `npm --prefix frontend run test -- --runInBand` | 150 suites, 3337 tests en verde |
| `npm --prefix frontend run build` | exit 0 (Next.js 16.4.6, Turbopack); solo avisos de Node 20 de `@supabase/supabase-js` |
| Playwright sobre `npm --prefix frontend run start` | clic → `data-theme="dark"` y `localStorage["rgb-theme"]="dark"`; recarga → sigue en oscuro; el menú móvil muestra el botón al pie |

### Comprobación manual con el build real

- Servidor de producción en `http://localhost:3000`, ruta `/opportunities/new` con las respuestas de `/api/me`, `/api/notices` y `/api/to-promote` simuladas con datos ficticios.
- 1280 × 800: captura en claro, clic en «Cambiar a tema oscuro», captura en oscuro, recarga y comprobación de que `data-theme` sigue en `dark`.
- 390 × 844: menú desplegado con la elección oscura guardada; el botón «Tema claro» se ve al pie.
- Sin parpadeo: el HTML servido lleva el script dentro de `<head>` y, con `localStorage["rgb-theme"]="dark"`, en `DOMContentLoaded` el `<html>` ya tiene `data-theme="dark"`; sin errores de consola ni de hidratación.
- No se usaron datos reales de clientes.

## Pantallazos (`screenshots/`, datos ficticios)

- [`theme-toggle-light-1280.png`](screenshots/theme-toggle-light-1280.png): tema claro, botón con luna y «Tema oscuro» al pie de la barra.
- [`theme-toggle-dark-1280.png`](screenshots/theme-toggle-dark-1280.png): tras el clic, tema oscuro, botón con sol y «Tema claro».
- [`theme-toggle-mobile-open-dark-390.png`](screenshots/theme-toggle-mobile-open-dark-390.png): móvil, menú desplegado en oscuro con el botón al pie.

## Pendiente

- Revisión del PR. No se mergea desde esta rama.
