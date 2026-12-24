/**
 * Composant Select — liste déroulante native, au style de `Input`.
 */
import { cn } from "@/lib/utils";
import { forwardRef } from "react";

export type SelectProps = React.SelectHTMLAttributes<HTMLSelectElement> & {
  /** Signale une erreur de validation : bordure et anneau « danger ». */
  invalid?: boolean;
};

export const Select = forwardRef<HTMLSelectElement, SelectProps>(
  ({ className, invalid = false, ...props }, ref) => (
    <select
      ref={ref}
      aria-invalid={invalid || undefined}
      className={cn(
        "h-10 w-full rounded-control border border-line bg-surface px-3 text-body text-ink transition-colors focus:border-primary focus:outline-none focus:ring-2 focus:ring-[var(--btn-ring)] disabled:cursor-not-allowed disabled:opacity-50",
        invalid && "border-danger focus:border-danger focus:ring-danger/20",
        className,
      )}
      {...props}
    />
  ),
);
Select.displayName = "Select";
