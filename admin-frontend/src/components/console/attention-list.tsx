/**
 * Zone « À traiter » de l'accueil.
 *
 * Trois anomalies au maximum (le serveur les plafonne) : au-delà, plus personne
 * ne lit. Chaque ligne mène à la liste **déjà filtrée** — constater sans agir
 * n'a pas d'intérêt dans une console.
 */
import Link from "next/link";
import { AlertTriangle, ChevronRight, Info } from "lucide-react";

import type { AdminAttentionItem } from "@/lib/types";

export function AttentionList({ items }: { items: AdminAttentionItem[] }) {
  if (items.length === 0) {
    return (
      <p className="rounded-card border border-line bg-surface px-4 py-6 text-body text-muted">
        Aucune anomalie détectée : tous les comptes ont un rôle, tous les
        établissements ont au moins un utilisateur.
      </p>
    );
  }

  return (
    <ul className="flex flex-col gap-2">
      {items.map((item) => {
        const Icon = item.severity === "warning" ? AlertTriangle : Info;
        return (
          <li key={item.key}>
            <Link
              href={item.href}
              className="flex items-center justify-between gap-3 rounded-card border border-line bg-surface px-4 py-3 transition-colors hover:border-primary hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
            >
              <span className="flex min-w-0 items-center gap-2.5">
                <Icon
                  className={
                    item.severity === "warning"
                      ? "h-4 w-4 shrink-0 text-warning"
                      : "h-4 w-4 shrink-0 text-info"
                  }
                  aria-hidden="true"
                />
                <span className="truncate text-body text-ink">{item.label}</span>
                <span className="tabular text-body font-medium text-ink">
                  {item.count}
                </span>
              </span>
              <ChevronRight
                className="h-4 w-4 shrink-0 text-faint"
                aria-hidden="true"
              />
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
