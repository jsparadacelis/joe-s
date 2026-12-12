import { Check } from "lucide-react";

export type Requirement = {
  label: string;
  met: boolean;
};

export type RequirementChecklistProps = {
  items: readonly Requirement[];
  /** The phase the requirements unlock, as «3 · Anteproyecto». */
  target: string;
};

function title(missing: number, total: number, target: string): string {
  if (missing === 0) return `Todos los requisitos cumplidos para promover a ${target}`;
  const verb = missing === 1 ? "Falta" : "Faltan";
  return `${verb} ${missing} de ${total} requisitos para promover a ${target}`;
}

/**
 * The exit-deliverable requirements (design system «Noche», PromoteChecklist): the count as the title, a
 * progress bar, and each requirement with its state in words. A pending requirement is an empty circle in
 * muted, not an error; a met one a check in `ok`.
 */
export function RequirementChecklist({ items, target }: RequirementChecklistProps) {
  const met = items.filter((item) => item.met).length;
  const missing = items.length - met;
  const percent = items.length === 0 ? 100 : Math.round((met / items.length) * 100);
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <p className="text-l font-bold leading-snug">{title(missing, items.length, target)}</p>
      <div
        role="progressbar"
        aria-label="Requisitos cumplidos"
        aria-valuemin={0}
        aria-valuemax={items.length}
        aria-valuenow={met}
        aria-valuetext={`${met} de ${items.length}`}
        className="h-1.5 w-full max-w-sm overflow-hidden rounded-full bg-surface-2"
      >
        <div className="h-full rounded-full bg-ok" style={{ width: `${percent}%` }} />
      </div>
      <ul aria-label="Requisitos" className="flex flex-col text-m">
        {items.map((item) => (
          <li key={item.label} className="flex min-h-10 items-center gap-3 border-b border-hair">
            {item.met ? (
              <span aria-hidden="true" className="flex size-[18px] shrink-0 items-center justify-center rounded-full bg-ok text-bg">
                <Check size={12} strokeWidth={3} />
              </span>
            ) : (
              <span aria-hidden="true" className="size-[18px] shrink-0 rounded-full border-2 border-control" />
            )}
            <span className={`flex-1 ${item.met ? "text-ink-2" : "font-semibold text-ink"}`}>{item.label}</span>
            <span className={`text-xs font-semibold ${item.met ? "text-ok" : "text-muted"}`}>{item.met ? "Cumplido" : "Falta"}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
