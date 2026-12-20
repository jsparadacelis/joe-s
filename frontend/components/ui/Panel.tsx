import type { ReactNode } from "react";

export type PanelProps = {
  title?: string;
  description?: string;
  /** Heading level; defaults to 2. */
  headingLevel?: 2 | 3;
  /** Id of the heading; when given, the section is a landmark region named by its title. */
  titleId?: string;
  children?: ReactNode;
};

export function Panel({ title, description, headingLevel = 2, titleId, children }: PanelProps) {
  const Heading = headingLevel === 2 ? "h2" : "h3";
  return (
    <section
      aria-labelledby={title && titleId ? titleId : undefined}
      className="flex min-w-0 flex-col gap-3.5 rounded-base border border-hair bg-surface p-[18px]"
    >
      {title ? (
        <div className="flex flex-col gap-1">
          <Heading id={titleId} className="wrap-anywhere text-l font-semibold">
            {title}
          </Heading>
          {description ? <p className="wrap-anywhere text-s text-muted">{description}</p> : null}
        </div>
      ) : null}
      {children}
    </section>
  );
}
