# RGB-53: arreglos tras la revisión del Tester

Origen: comentario del Tester en la página de RGB-53 en Notion. Solo front; sin cambios de back.

## Hallazgos y arreglo

1. **Bug (medio): la lista «Equipo del estudio» no se refresca tras invitar desde la cabecera.**
   - `lib/members.ts` exporta `MEMBERS_CHANGED_EVENT = "rgb:members-changed"` y `notifyMembersChanged()` (lanza un `CustomEvent` en `window`).
   - `InviteButton` llama a `notifyMembersChanged()` cuando la invitación se crea (nunca si falla).
   - `TeamEditor` escucha el evento y vuelve a cargar la lista con su `reload()`. Es el único cambio en `TeamEditor.tsx` (RGB-48 lo tocará después).
   - Test rojo primero: `InviteButton` y `TeamEditor` montados juntos; invitar desde el diálogo muestra la nueva fila sin volver a montar nada.
2. **Hueco (bajo): «Invitar a alguien» lo ve cualquier rol.**
   - `lib/me.ts` exporta `canInvite(role)`: verdadero solo para `partner` y `director`.
   - `Topbar` pide el rol a `GET /api/me` (`fetchMe` con el cliente por defecto, que vale en modo `dev` y `supabase`) y solo pinta `InviteButton` si `canInvite`. Mientras carga o si falla, no lo pinta. El fetcher es inyectable (`meFetcher`) para los tests.
   - El servidor sigue siendo quien decide (403); esto solo evita mostrar un botón que no sirve.
   - Test rojo primero: `Topbar` con rol `architect` no tiene el botón; con `partner` y `director` sí.
3. **Hueco (bajo, 360 px): el texto del botón se parte en varias líneas.**
   - `whitespace-nowrap` en el botón de la cabecera. Test que comprueba la clase.
   - No se pliega la barra lateral (lo hace RGB-48).

## Tests existentes afectados
Los tests que renderizan `Topbar` o `AppShell` y esperan el botón (`Topbar-invite`, `Topbar-account`, `keyboard-focus`) necesitan un rol con permiso (fetcher inyectado o `fetch` simulado). Se ajustan justificándolo en el log; no se debilitan.

## Archivos
`frontend/lib/members.ts`, `frontend/lib/me.ts`, `frontend/components/layout/InviteButton.tsx`, `frontend/components/layout/Topbar.tsx`, `frontend/components/settings/TeamEditor.tsx` (solo el oyente), tests en `frontend/__tests__/`, pantallazos en `docs/plans/RGB-53/screenshots/`.

## Flujo
Escritor de tests → Desarrollador → Tester (build real en el puerto 3053, pantallazos claro y oscuro) → Juez (Opus) → PR.
