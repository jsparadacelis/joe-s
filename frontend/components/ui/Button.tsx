import type { ButtonHTMLAttributes, Ref } from "react";

export type ButtonVariant = "default" | "primary" | "point";
export type ButtonSize = "md" | "sm";

export type ButtonProps = Omit<ButtonHTMLAttributes<HTMLButtonElement>, "type"> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
  type?: "button" | "submit" | "reset";
  /** React 19 passes `ref` as a prop; it reaches the <button> through the rest props. */
  ref?: Ref<HTMLButtonElement>;
};

const VARIANTS: Record<ButtonVariant, string> = {
  default: "bg-surface text-ink border-control font-bold hover:bg-surface-2",
  primary: "bg-point text-on-point border-point font-extrabold hover:opacity-90",
  /** Alias of `primary`, kept for existing call sites. */
  point: "bg-point text-on-point border-point font-extrabold hover:opacity-90",
};

const SIZES: Record<ButtonSize, string> = {
  md: "min-h-control px-4 text-m",
  sm: "min-h-8 px-3 text-s",
};

/** Classes of a button; shared with `ButtonLink` so a link that looks like a button uses the same tokens. */
export function buttonClassName(variant: ButtonVariant = "default", size: ButtonSize = "md", className = ""): string {
  return `inline-flex items-center justify-center gap-2 rounded-base border leading-tight disabled:cursor-not-allowed disabled:border-hair disabled:bg-surface-2 disabled:text-muted disabled:opacity-100 ${VARIANTS[variant]} ${SIZES[size]} ${className}`;
}

export function Button({
  variant = "default",
  size = "md",
  type = "button",
  className = "",
  ...rest
}: ButtonProps) {
  return <button type={type} className={buttonClassName(variant, size, className)} {...rest} />;
}
