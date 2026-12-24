/**
 * Composant Button — utilisé partout dans l'application.
 *
 * Design « GEA ERP » : aplats de la couleur primaire (violet par défaut),
 * contour neutre, rayon 7 px. Les couleurs restent pilotées par le thème
 * personnalisable (`ThemeSelector`).
 */
import { cn } from "@/lib/utils";
import { cva, type VariantProps } from "class-variance-authority";
import { Loader2 } from "lucide-react";
import { forwardRef } from "react";

/** Style de bouton, à poser aussi sur un lien. */
export const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-control font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)] focus-visible:ring-offset-1 focus-visible:ring-offset-surface disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        default:
          "bg-[var(--btn-primary-bg)] text-white hover:bg-[var(--btn-primary-hover)] active:bg-[var(--btn-primary-active)]",
        secondary:
          "bg-secondary text-white hover:bg-secondary-hover active:bg-secondary/90",
        outline:
          "border border-line bg-surface text-ink hover:bg-subtle active:border-faint",
        ghost: "text-muted hover:bg-subtle hover:text-ink active:bg-subtle",
        link: "text-primary underline-offset-4 hover:underline",
        destructive:
          "bg-[var(--btn-danger-bg)] text-white hover:bg-[var(--btn-danger-hover)] active:bg-[var(--btn-danger-active)]",
        /** Action métier réussie : encaisser, valider, réceptionner. */
        success:
          "bg-[var(--btn-success-bg)] text-white hover:bg-[var(--btn-success-hover)] active:bg-[var(--btn-success-active)]",
        /** Action risquée réversible : annuler un document, rouvrir. */
        warning:
          "bg-[var(--btn-warning-bg)] text-white hover:bg-[var(--btn-warning-hover)] active:bg-[var(--btn-warning-active)]",
      },
      size: {
        default: "h-10 px-4 text-body",
        sm: "h-8 px-3 text-body",
        lg: "h-12 px-6 text-body",
        icon: "h-10 w-10",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  },
);

export type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> &
  VariantProps<typeof buttonVariants> & {
    /** Affiche un indicateur et désactive le bouton sans vider son libellé. */
    loading?: boolean;
  };

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  (
    { className, variant, size, loading = false, disabled, children, ...props },
    ref,
  ) => (
    <button
      className={cn(buttonVariants({ variant, size, className }))}
      ref={ref}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...props}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
      {children}
    </button>
  ),
);
Button.displayName = "Button";
