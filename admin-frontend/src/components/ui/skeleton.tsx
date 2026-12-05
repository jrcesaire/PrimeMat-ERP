/**
 * Bloc de chargement.
 *
 * Un écran d'administration affiche des chiffres : un squelette qui conserve la
 * place évite que la page « saute » quand les données arrivent (CLS).
 */
import { cn } from "@/lib/utils";

export function Skeleton({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      aria-hidden="true"
      className={cn("animate-pulse rounded-control bg-subtle", className)}
      {...props}
    />
  );
}

/**
 * État de chargement accessible : le texte est lu par les lecteurs d'écran, le
 * squelette ne l'est pas.
 */
export function LoadingBlock({
  label = "Chargement…",
  className,
}: {
  label?: string;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col gap-3", className)} role="status">
      <span className="sr-only">{label}</span>
      <Skeleton className="h-6 w-40" />
      <Skeleton className="h-4 w-full" />
      <Skeleton className="h-4 w-2/3" />
    </div>
  );
}
