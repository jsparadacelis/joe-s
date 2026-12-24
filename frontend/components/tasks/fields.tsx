"use client";

import type { ReactNode } from "react";
import { ApiError } from "@/lib/api";

/** Shared bits of the task board forms (RGB-40). */

export const CONTROL = "w-full min-w-0 rounded-base border bg-surface px-3 py-2 text-m text-ink";
const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";

/** Ignores the second click of a double click: a keyboard click has detail 0. */
export const isRepeatClick = (event: { detail: number }) => event.detail >= 2;

/** On a submit button: the second click of a double click does not submit again. */
export const ignoreRepeatSubmit = (event: { detail: number; preventDefault: () => void }) => {
  if (isRepeatClick(event)) event.preventDefault();
};

export type PlacedError = { field?: string; message: string };

/** Where a failed write is shown: next to a field (422 naming one of `fields`) or in an alert. */
export function placeError(caught: unknown, fields: readonly string[]): PlacedError {
  if (caught instanceof ApiError) {
    if (caught.status === 422 && caught.field && fields.includes(caught.field)) {
      return { field: caught.field, message: caught.message };
    }
    return { message: caught.message };
  }
  return { message: UNEXPECTED_MESSAGE };
}

export type FieldProps = {
  id: string;
  label: string;
  error?: string;
  hint?: string;
  className?: string;
  children: (control: {
    id: string;
    "aria-invalid": true | undefined;
    "aria-describedby": string | undefined;
    className: string;
  }) => ReactNode;
};

/** A label, its control and the error next to it. */
export function Field({ id, label, error, hint, className = "", children }: FieldProps) {
  const described = [hint ? `${id}-hint` : null, error ? `${id}-error` : null].filter(Boolean).join(" ");
  return (
    <div className={`flex min-w-0 flex-col gap-1.5 ${className}`}>
      <label htmlFor={id} className="text-s font-medium">
        {label}
      </label>
      {children({
        id,
        "aria-invalid": error ? true : undefined,
        "aria-describedby": described || undefined,
        className: `${CONTROL} ${error ? "border-bad" : "border-hair"}`,
      })}
      {hint ? (
        <p id={`${id}-hint`} className="text-xs text-muted">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={`${id}-error`} className="text-s text-bad">
          {error}
        </p>
      ) : null}
    </div>
  );
}
