# RGB-11 · Arreglos de la revisión del 2026-12-09 (front)

Origen: comentario «Revisión y auditoría · 2026-12-09» en la página RGB-11 de Notion, más la observación de la revisión en producción del 2026-12-10. Solo front, sin cambios de API. Rama `rgb-11/review-fixes`.

## Estado de partida

- **B1** (Plan y tiempos contradice la cartera): **ya resuelto** por RGB-23 (B) «Plan y tiempos con el reloj real». Comprobado en producción el 2026-12-10: PRY-2026-001 muestra «4,1 / 3 sem.» y «Plan superado» tanto en la cartera como en «Plan y tiempos». No se toca.
- **B2, B3 y B4**: abiertos. Son el alcance de este PR.

## B2 · Hito vencido sin aviso

Un hito cuya fecha es anterior a «hoy» se muestra igual que uno futuro.

- «Hoy» es `asOf` de la cartera (lo da la API; no se usa el reloj del navegador). En «Plan y tiempos» no hay `asOf` en la lectura del hito: se usa la fecha local del navegador formateada `AAAA-MM-DD` mediante una función pura con `today` inyectable, para que los tests sean deterministas.
- Función pura en `lib/next-milestone.ts`: `milestoneDaysOverdue(dueOn: string | null, today: string): number` (0 si no hay fecha o no ha vencido) y `milestoneOverdueText(days)` → «Vencido hace 1 día» / «Vencido hace N días» (masculino: «el hito»; la pausa usa «Vencida»).
- **Cartera** (`PortfolioTable.tsx`, columna «Próximo hito»): bajo la fecha, si vence, el texto en `text-xs font-medium text-bad`, igual que la pausa vencida. Texto, no solo color.
- **Editor** (`NextMilestoneEditor.tsx`, en reposo): el mismo texto junto a la fecha.
- «Hitos en 7 días» no cambia (un vencido sigue sin contar).

## B3 · Nombre accesible pegado

El enlace de la fila se lee «PRY-2026-001Test Sebas». Separar código y nombre para que el nombre accesible sea «PRY-2026-001 Test Sebas» (un espacio dentro del `<a>`, p. ej. `{" "}` entre los dos `span` o un `sr-only`), sin cambiar el aspecto.

## B4 · Filtro «Responsable» por nombre

Los `<option>` usan el nombre visible como valor, así que dos personas con el mismo nombre se fusionan.

- `PortfolioRow` gana `ownerId: string | null` (de `owner_id`; los ejemplos `PRY-EJ-*` reciben un id ficticio estable).
- El filtro compara por `ownerId`; las opciones son pares `{ id, label }` únicos por id, ordenados por etiqueta; la etiqueta repetida se desambigua añadiendo un sufijo (« (2)») solo si hay colisión de nombre con ids distintos.
- Filas sin responsable (`ownerId` null): una opción «Sin responsable» con un valor centinela propio (no colisiona con ningún id).

## Tests (rojo primero)

`__tests__/lib/next-milestone.test.ts` (días vencidos, hoy, sin fecha, texto singular/plural), `PortfolioTable.test.tsx` (texto de vencido en la fila; nombre accesible del enlace con espacio), `PortfolioView`/`portfolio.test.ts` (filtro por id con dos personas homónimas; «Sin responsable»), `NextMilestoneEditor.test.tsx` (vencido en reposo con `today` inyectado). jest-axe en lo tocado.

## Criterios

- [ ] B2: un hito vencido muestra «Vencido hace N días» en la cartera y en «Plan y tiempos»; uno de hoy o futuro, no.
- [ ] B3: `getByRole('link', { name: 'PRY-2026-001 Test Sebas' })` (o el equivalente con los datos de ejemplo) encuentra el enlace.
- [ ] B4: dos responsables homónimos con ids distintos son dos opciones y filtran por separado.
- [ ] `lint`, `typecheck`, `test` y `build` en verde; código y tests en inglés, UI en español, solo tokens.
- [ ] Pantallazos claro y oscuro en `docs/plans/RGB-11/screenshots/review-fixes-*.png` (cartera con un hito vencido; editor con hito vencido), con datos ficticios.

## Flujo

Escritor de tests → Desarrollador → Tester (build real, pantallazos) → Juez. Log en `implementation_log.md` (sección «Arreglos de la revisión»).
