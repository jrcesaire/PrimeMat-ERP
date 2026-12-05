/**
 * Verrou de marque de la console : « PrimeMat | Console ».
 *
 * **Pourquoi ce n'est pas un fichier SVG figé.** Le logotype de l'ERP est
 * vectorisé (Montserrat converti en contours). Le suffixe « Console » doit être
 * lisible à toutes les tailles et suivre la couleur du texte : on le compose donc
 * en HTML/CSS avec la police de l'interface, plutôt que d'embarquer une police
 * vivante dans un SVG (interdit dans un fichier de production) ou de figer une
 * seconde fois des contours.
 *
 * Le **symbole** reste le fichier de marque officiel : même géométrie que
 * `brand/primemat-symbol.svg`, `currentColor` pour se colorer selon le contexte.
 * L'accent vert est la seule différence — c'est la signature de la console.
 */
import { cn } from "@/lib/utils";

export function AdminSymbol({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 232 169"
      role="img"
      aria-label="PrimeMat"
      className={cn("h-5 w-7 shrink-0 text-primary", className)}
    >
      <g transform="translate(-12.00 -43.00)">
        <path
          fill="currentColor"
          d="M28 156 L84 59 L128 135.2 L172 59 L228 156 L228 196 L172 99 L128 175.2 L84 99 L28 196 Z"
        />
      </g>
    </svg>
  );
}

export function AdminLockup({
  className,
  size = "default",
}: {
  className?: string;
  /** `compact` : symbole + « Console » seulement (barre latérale repliée). */
  size?: "default" | "compact";
}) {
  return (
    <span className={cn("inline-flex items-baseline gap-2", className)}>
      <AdminSymbol className={size === "compact" ? "h-4 w-6" : "h-5 w-7"} />
      {size === "default" && (
        <span className="text-title font-semibold tracking-tight text-ink">
          PrimeMat
        </span>
      )}
      <span aria-hidden="true" className="mx-0.5 h-4 w-px self-center bg-line" />
      <span className="text-small font-medium text-muted">Console</span>
    </span>
  );
}
