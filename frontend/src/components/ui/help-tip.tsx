"use client";

/**
 * Pastille « ? » d'aide contextuelle.
 *
 * Une info-bulle native (`title`) suffit ici : elle est accessible, ne
 * nécessite aucune dépendance et reste lisible sur tablette (appui long).
 */
export function HelpTip({ label }: { label: string }) {
  return (
    <span
      role="img"
      aria-label={label}
      title={label}
      className="inline-flex h-4 w-4 shrink-0 cursor-help items-center justify-center rounded-full border border-line text-micro font-semibold leading-none text-faint"
    >
      ?
    </span>
  );
}
