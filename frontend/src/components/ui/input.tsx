/**
 * Composant Input — champ de saisie.
 *
 * Design « GEA ERP » : rayon 7 px, bordure neutre, anneau de focus primaire.
 * Les couleurs de focus suivent le thème personnalisable.
 */
import { cn } from "@/lib/utils";
import { forwardRef } from "react";

export type InputProps = React.InputHTMLAttributes<HTMLInputElement> & {
  /** Signale une erreur de validation : bordure et anneau « danger ». */
  invalid?: boolean;
};

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ className, type, invalid = false, ...props }, ref) => (
    <input
      type={type}
      aria-invalid={invalid || undefined}
      className={cn(
        "flex h-10 w-full rounded-control border border-line bg-surface px-3 py-2 text-body text-ink transition-colors placeholder:text-ghost focus:border-primary focus:outline-none focus:ring-2 focus:ring-[var(--btn-ring)] disabled:cursor-not-allowed disabled:opacity-50",
        invalid && "border-danger focus:border-danger focus:ring-danger/20",
        className,
      )}
      ref={ref}
      {...props}
    />
  ),
);
Input.displayName = "Input";
