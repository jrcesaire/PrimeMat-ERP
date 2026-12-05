/**
 * Libellé de champ — toujours associé à un contrôle (`htmlFor`).
 */
import { cn } from "@/lib/utils";
import { forwardRef } from "react";

export const Label = forwardRef<
  HTMLLabelElement,
  React.LabelHTMLAttributes<HTMLLabelElement>
>(({ className, ...props }, ref) => (
  <label
    ref={ref}
    className={cn("text-small font-medium text-ink", className)}
    {...props}
  />
));
Label.displayName = "Label";
