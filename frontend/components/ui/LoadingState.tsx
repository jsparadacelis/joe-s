export type LoadingStateProps = {
  /** What is loading, in Spanish («Cargando la cartera…»); announced politely and shown small. */
  label: string;
  /** Skeleton figure cards drawn above the rows, like a summary of key figures. */
  figures?: number;
  /** Skeleton rows, like the lines of a table or a list. */
  lines?: number;
};

// Fixed, slightly uneven widths so the skeleton reads as content and not as a bar chart.
const ROW_WIDTHS = ["w-11/12", "w-10/12", "w-full", "w-9/12", "w-11/12", "w-8/12"];

/** Placeholder shaped like the content that is coming (design system «Noche»: «Loading has a shape»). */
export function LoadingState({ label, figures = 0, lines = 3 }: LoadingStateProps) {
  return (
    <div role="status" aria-label={label} className="flex flex-col gap-3">
      <span className="text-s text-muted">{label}</span>
      {figures > 0 ? (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {Array.from({ length: figures }, (_, index) => (
            <div
              key={index}
              data-skeleton="figure"
              aria-hidden="true"
              className="flex flex-col gap-2.5 rounded-lg border border-hair bg-surface p-4"
            >
              <div className="h-3 w-1/2 rounded-full bg-surface-2" />
              <div className="h-7 w-1/3 rounded-full bg-surface-2" />
            </div>
          ))}
        </div>
      ) : null}
      {Array.from({ length: lines }, (_, index) => (
        <div
          key={index}
          data-skeleton="row"
          aria-hidden="true"
          className={`h-3 rounded-full bg-surface-2 ${ROW_WIDTHS[index % ROW_WIDTHS.length]}`}
        />
      ))}
    </div>
  );
}
