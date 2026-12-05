/**
 * Fil des dernières actions d'administration.
 *
 * Les codes d'action (`user.revoke`, `agency.archive`…) sont traduits en
 * français par `lib/audit` — **la même table que l'écran Journal**, pour qu'un
 * code ne puisse pas être traduit ici et brut là-bas. Un code inconnu reste
 * affiché tel quel : mieux vaut un code exact qu'une traduction inventée.
 *
 * Le libellé est autorisé à se couper (`break-words`) : sans cela, un code
 * comme `journal_entry.created` est un mot insécable qui élargit la page et
 * provoque un défilement horizontal sur mobile.
 */
import { describeAction } from "@/lib/audit";
import { formatRelative } from "@/lib/format";
import type { AdminActivityItem } from "@/lib/types";

export function ActivityFeed({ items }: { items: AdminActivityItem[] }) {
  if (items.length === 0) {
    return (
      <p className="rounded-card border border-line bg-surface px-4 py-6 text-body text-muted">
        Aucune action d&apos;administration enregistrée pour l&apos;instant.
      </p>
    );
  }

  return (
    <ul className="divide-y divide-line overflow-hidden rounded-card border border-line bg-surface">
      {items.map((entry) => (
        <li
          key={entry.id}
          className="flex min-w-0 flex-wrap items-baseline justify-between gap-x-3 gap-y-1 px-4 py-2.5"
        >
          <span className="min-w-0 break-words text-body text-ink">
            <span className="font-medium">{describeAction(entry.action)}</span>
            {entry.entity_type && (
              <span className="text-muted">
                {" "}
                · {entry.entity_type}
                {entry.entity_id ? ` #${entry.entity_id}` : ""}
              </span>
            )}
          </span>
          <span className="flex min-w-0 items-baseline gap-2 text-small text-faint">
            {entry.user_email && (
              <span className="truncate" title={entry.user_email}>
                {entry.user_email}
              </span>
            )}
            <span className="whitespace-nowrap tabular">
              {formatRelative(entry.created_at)}
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}

