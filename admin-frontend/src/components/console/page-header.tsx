/**
 * En-tête de page : titre, phrase de contexte, action principale éventuelle.
 *
 * Le titre est le seul `<h1>` de l'écran ; les titres de cartes sont des `<h2>`
 * (hiérarchie respectée, plan §7.7).
 */
export function PageHeader({
  title,
  description,
  meta,
  actions,
}: {
  title: string;
  description?: string;
  /** Information factuelle à droite (heure de calcul, périmètre). */
  meta?: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="font-semibold text-page text-ink">{title}</h1>
        {description && (
          <p className="mt-1 max-w-[70ch] text-body text-muted">{description}</p>
        )}
      </div>
      <div className="flex items-center gap-2">
        {meta && <span className="text-small text-faint tabular">{meta}</span>}
        {actions}
      </div>
    </div>
  );
}
