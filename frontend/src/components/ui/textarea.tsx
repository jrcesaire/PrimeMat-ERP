"use client";

import type { TextareaHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

/** Zone de texte standard du design system. */
export function Textarea({
  className,
  invalid = false,
  ...props
}: TextareaHTMLAttributes<HTMLTextAreaElement> & { invalid?: boolean }) {
  return (
    <textarea
      aria-invalid={invalid || undefined}
      className={cn(
        "w-full rounded-control border border-line bg-surface px-3 py-2 text-body text-ink transition-colors placeholder:text-ghost focus:border-primary focus:outline-none focus:ring-2 focus:ring-[var(--btn-ring)] disabled:cursor-not-allowed disabled:opacity-50",
        invalid && "border-danger focus:border-danger focus:ring-danger/20",
        className,
      )}
      {...props}
    />
  );
}
