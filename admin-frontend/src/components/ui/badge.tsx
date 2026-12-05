/**
 * Pastille d'état — repose sur les jetons sémantiques, donc sur les deux thèmes.
 */
import { cn } from "@/lib/utils";
import { HTMLAttributes } from "react";

export type BadgeVariant =
  | "default"
  | "secondary"
  | "destructive"
  | "outline"
  | "success"
  | "warning"
  | "info";

const VARIANTS: Record<BadgeVariant, string> = {
  default: "border-transparent bg-ink text-surface",
  secondary: "border-transparent bg-subtle text-muted",
  destructive: "border-transparent bg-danger-soft text-danger",
  outline: "border-line text-muted",
  success: "border-transparent bg-success-soft text-success",
  warning: "border-transparent bg-warning-soft text-warning",
  info: "border-transparent bg-info-soft text-info",
};

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

export function Badge({ className, variant = "default", ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-chip border px-2.5 py-0.5 text-tiny font-medium",
        VARIANTS[variant],
        className,
      )}
      {...props}
    />
  );
}
