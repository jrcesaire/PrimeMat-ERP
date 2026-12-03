/**
 * Tuile flottante « Livraisons prévues » du tableau de bord.
 *
 * Colonne de droite collante : chaque bon de livraison planifié par un
 * encaissement (acompte ou solde de facture) y apparaît avec sa date attendue,
 * le client, l'adresse et la facture d'origine.
 */
"use client";

import Link from "next/link";
import {
  CalendarClock,
  ChevronRight,
  MapPin,
  Receipt,
  Truck,
} from "lucide-react";

import { usePlannedDeliveries } from "@/hooks/usePlannedDeliveries";
import { cn, formatDate } from "@/lib/utils";

/** Pastille d'échéance : retard, aujourd'hui, demain, à venir. */
function dueLabel(days: number | null): { label: string; tone: string } {
  if (days === null) {
    return { label: "Date à définir", tone: "bg-subtle text-muted" };
  }
  if (days < 0) {
    return {
      label: `Retard ${Math.abs(days)} j`,
      tone: "bg-danger-soft text-danger",
    };
  }
  if (days === 0) return { label: "Aujourd'hui", tone: "bg-warning-soft text-warning" };
  if (days === 1) return { label: "Demain", tone: "bg-warning-soft text-warning" };
  return { label: `Dans ${days} j`, tone: "bg-info-soft text-info" };
}

export function PlannedDeliveries() {
  const { data: deliveries = [], isLoading } = usePlannedDeliveries(8);

  return (
    // `self-start` est indispensable : un élément de grille est étiré sur toute
    // la hauteur de la rangée par défaut, ce qui annule `position: sticky`.
    <aside className="planned-tile flex flex-col rounded-card bg-surface p-4 xl:sticky xl:top-4 xl:h-[calc(100vh-8.5rem)] xl:self-start">
      <div className="flex shrink-0 items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-body font-semibold text-ink">
          <Truck className="h-4 w-4 text-primary" />
          Livraisons prévues
        </h2>
        <span className="rounded-chip bg-primary-soft px-2 py-0.5 text-micro font-medium text-primary">
          {deliveries.length}
        </span>
      </div>
      <p className="mt-1 shrink-0 text-small text-muted">
        Planifiées 72 h après encaissement d&apos;un acompte ou du solde.
      </p>

      {/* Seule cette zone défile : la tuile garde sa hauteur d'écran et le pied
          reste visible, indépendamment du défilement du tableau de bord. */}
      <div className="planned-scroll mt-4 min-h-0 flex-1 overflow-y-auto pr-1">
      {isLoading ? (
        <div className="mt-4 space-y-2">
          {[0, 1, 2].map((index) => (
            <div
              key={index}
              className="h-[74px] animate-pulse rounded-control bg-subtle"
            />
          ))}
        </div>
      ) : deliveries.length === 0 ? (
        <p className="mt-4 rounded-control bg-subtle px-3 py-4 text-small text-muted">
          Aucune livraison prévue. Encaisser une facture programme
          automatiquement sa livraison.
        </p>
      ) : (
        <ul className="space-y-2">
          {deliveries.map((delivery) => {
            const due = dueLabel(delivery.days_left);
            return (
              <li
                key={delivery.id}
                className="rounded-control border border-line bg-canvas p-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="min-w-0">
                    <span className="block truncate text-small font-semibold text-ink">
                      {delivery.partner ?? "Client inconnu"}
                    </span>
                    <span className="block font-mono text-tiny text-faint">
                      {delivery.reference}
                    </span>
                  </span>
                  <span
                    className={cn(
                      "shrink-0 rounded-chip px-2 py-0.5 text-micro font-medium",
                      due.tone,
                    )}
                  >
                    {due.label}
                  </span>
                </div>
                <div className="mt-2 space-y-1 text-tiny text-muted">
                  <p className="flex items-center gap-1.5">
                    <CalendarClock className="h-3 w-3 shrink-0 text-faint" />
                    {delivery.expected_date
                      ? formatDate(delivery.expected_date)
                      : "—"}
                  </p>
                  {delivery.address && (
                    <p className="flex items-center gap-1.5">
                      <MapPin className="h-3 w-3 shrink-0 text-faint" />
                      <span className="truncate">{delivery.address}</span>
                    </p>
                  )}
                  {delivery.invoice_reference && (
                    <p className="flex items-center gap-1.5">
                      <Receipt className="h-3 w-3 shrink-0 text-faint" />
                      Facture {delivery.invoice_reference}
                    </p>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
      </div>

      <Link
        href="/dashboard/delivery"
        className="mt-3 flex shrink-0 items-center justify-center gap-1 border-t border-line pt-2 text-small text-primary hover:underline"
      >
        Voir toutes les livraisons
        <ChevronRight className="h-3 w-3" />
      </Link>
    </aside>
  );
}
