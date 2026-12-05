# RGB-48 · Correcciones tras la revisión del Tester

Rama `fix/RGB-48-review`, sobre `origin/main` (ya con RGB-53: `canInvite` en `frontend/lib/me.ts` y el evento `rgb:members-changed`, que se reutilizan).

## Hallazgos y corrección

1. **Un arquitecto ve el formulario y los botones «Retirar acceso»** (la API responde 403 `no_authority`).
   `TeamEditor` pide el rol a `GET /api/me` (prop `meFetcher`, por defecto `fetchMe`) y solo muestra el formulario «Invitar a una persona» y los botones de retirar si `canInvite(role)` (socio o director). Mientras carga el rol o si falla, se ocultan (igual que el botón de la cabecera). La lista se sigue viendo.
2. **Una persona puede retirarse el acceso a sí misma.**
   - Back: nuevo error de dominio `CannotRevokeSelf` (código `cannot_revoke_self`, mensaje «No puedes retirarte el acceso a ti mismo. Pide a otro socio o director que lo haga.»). `ManageMembers.revoke` lo devuelve (y lo audita como rechazo) cuando `member.user_id == context.user_id`. La ruta lo mapea a 409.
   - Cómo sabe el front cuál es su fila: `/api/me` no conoce el id de miembro ni el correo, así que la lista `GET /api/members` añade `is_self` (booleano, calculado en el servidor con `member.user_id == context.user_id`). En esa fila no hay botón «Retirar acceso». Desviación consciente frente a «usar /api/me»: evita exponer ids de usuario y no cambia `RequestContext`.
3. **Tras confirmar un retiro, el foco va a un `div tabindex=-1` sin nombre.** El foco pasa al aviso «Acceso retirado a …» (`role="status"`, con nombre accesible por su texto, `tabIndex=-1`). El contenedor de la tabla pierde `tabIndex`.
4. **A 360 px la barra lateral no se pliega y la página se desborda.** Por debajo de `md` la barra lateral se oculta (`hidden md:flex`) y la cabecera muestra un botón «Menú» (`md:hidden`, `aria-expanded`, `aria-controls`) que la abre como panel fijo; se cierra al navegar, con Escape o con el botón. En escritorio no cambia nada. Se revisan los rellenos de cabecera y `main` en móvil si siguen desbordando.

## Archivos

- `backend/app/study/domain/errors.py`, `backend/app/study/application/manage_members.py`, `backend/app/api/member_routes.py`
- `backend/tests/study/domain/test_errors.py`, `backend/tests/study/application/test_manage_members.py`, `backend/tests/api/test_member_routes.py`
- `frontend/lib/members.ts` (`is_self`), `frontend/components/settings/TeamEditor.tsx`
- `frontend/components/layout/AppShell.tsx`, `Sidebar.tsx`, `Topbar.tsx`
- `frontend/__tests__/components/settings/TeamEditor.test.tsx`, `frontend/__tests__/components/layout/AppShell-responsive.test.tsx` (nuevo)

## Flujo

Escritor de tests (rojo) → Desarrollador (verde) → Tester (build real, navegador, pantallazos claro/oscuro a 360 px y escritorio en `docs/plans/RGB-48/screenshots/`) → Juez (Opus).
