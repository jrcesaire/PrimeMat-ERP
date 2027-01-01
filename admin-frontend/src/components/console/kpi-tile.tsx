/**
 * Tuile d'indicateur.
 *
 * Anatomie imposée (plan §7.1 et skill de conception de tableau de bord) :
 * libellé discret, **grand chiffre**, puis une ligne qui répond à « comparé à
 * quoi ? » — une base (proportion) ou un écart daté. Aucune phrase
 * d'explication : elle vit dans l'infobulle (`title`).
 */
import Link from "next/link";

import { formatCount, formatDelta, type Delta } from "@/lib/format";
import { cn } from "@/lib/utils";

export interface KpiTileProps {
  label: string;
  value: number;
  /** Base de comparaison : « sur 12 », « était 4 »… */
  hint?: string;
  /** Écart calculé (facultatif) — il remplace `hint` sur la ligne secondaire. */
  change?: Delta | null;
  /** Lien vers la liste déjà filtrée. */
  href?: string;
  /** `attention` : la valeur mérite un coup d'œil (ambre, pas rouge). */
  tone?: "neutral" | "attention";
  /** Explication longue, en infobulle uniquement. */
  title?: string;
}

export function KpiTile({
  label,
  value,
  hint,
  change,
  href,
  tone = "neutral",
  title,
}: KpiTileProps) {
  const secondary = change ? formatDelta(change) : hint;

  const body = (
    <div className="flex h-full flex-col justify-between gap-3 rounded-card border border-line bg-surface p-4">
      <p className="text-small font-medium text-muted">{label}</p>
      <div>
        <p
          className={cn(
            "font-semibold text-metric tabular",
            tone === "attention" ? "text-warning" : "text-ink",
          )}
        >
          {formatCount(value)}
        </p>
        {secondary && (
          <p className="mt-1 text-small text-faint">{secondary}</p>
        )}
      </div>
    </div>
  );

  if (!href) return <div title={title}>{body}</div>;

  return (
    <Link
      href={href}
      title={title}
      className="rounded-card focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)] [&>div]:transition-colors [&>div:hover]:border-primary [&>div:hover]:bg-primary-soft"
    >
      {body}
    </Link>
  );
}
