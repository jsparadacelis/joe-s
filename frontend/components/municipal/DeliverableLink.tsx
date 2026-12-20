import Link from "next/link";
import type { Deliverable } from "@/lib/deliverables";

export type DeliverableLinkProps = {
  code: string;
  /** «Versión emitida», «Corrección»… */
  label: string;
  deliverableId: string;
  version: number;
  deliverables: readonly Deliverable[];
};

/** A version of a deliverable, by name when it is loaded, leading to the deliverables tab of the project. */
export function DeliverableLink({ code, label, deliverableId, version, deliverables }: DeliverableLinkProps) {
  const name = deliverables.find((d) => d.id === deliverableId)?.name ?? "Entregable";
  return (
    <Link href={`/projects/${encodeURIComponent(code)}/deliverables`} className="wrap-anywhere text-s font-medium text-ink underline underline-offset-2">
      {`${label}: ${name} v${version}`}
    </Link>
  );
}
