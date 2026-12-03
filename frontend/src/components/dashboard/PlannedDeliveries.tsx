/**
 * Tuile flottante « Livraisons prévues » du tableau de bord.
 *
 * Colonne de droite collante : chaque bon de livraison planifié par le
 * **premier** encaissement d'une facture (acompte) y apparaît avec sa date
 * attendue, le client, l'adresse et la facture d'origine.
 *
 * La date est **modifiable ici même** — y compris pour la laisser
 * « à préciser » quand le client a payé sans être prêt à réceptionner (ou que
 * la marchandise n'est pas disponible). Un encaissement ultérieur (solde) ne
 * déplace jamais l'échéance.
 */
"use client";

import Link from "next/link";
import { useState } from "react";
import {
  CalendarClock,
  ChevronRight,
  MapPin,
  Pencil,
  Receipt,
  Truck,
  X,
} from "lucide-react";

import {
  type PlannedDelivery,
  usePlannedDeliveries,
  useUpdateDeliverySchedule,
} from "@/hooks/usePlannedDeliveries";
import { cn, formatDate } from "@/lib/utils";

/** Pastille d'échéance : à préciser, retard, aujourd'hui, demain, à venir. */
function dueLabel(days: number | null): { label: string; tone: string } {
  if (days === null) {
    return { label: "À préciser", tone: "bg-subtle text-muted" };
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

/** Une ligne de la tuile, avec édition inline de la date prévue. */
function PlannedDeliveryRow({ delivery }: { delivery: PlannedDelivery }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(delivery.expected_date ?? "");
  const schedule = useUpdateDeliverySchedule();

  const due = dueLabel(delivery.days_left);

  function startEditing() {
    setDraft(delivery.expected_date ?? "");
    setEditing(true);
  }

  function save(expectedDate: string | null) {
    schedule.mutate(
      { deliveryId: delivery.id, expectedDate },
      { onSuccess: () => setEditing(false) },
    );
  }

  return (
    <li className="rounded-control border border-line bg-canvas p-3">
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

      {editing ? (
        <div className="mt-2 space-y-2">
          <div className="flex items-center gap-1">
            <input
              type="date"
              value={draft}
              disabled={schedule.isPending}
              onChange={(event) => setDraft(event.target.value)}
              aria-label={`Date de livraison prévue pour ${delivery.reference}`}
              className="min-w-0 flex-1 rounded-control border border-line bg-surface px-2 py-1 text-tiny text-ink"
            />
            <button
              type="button"
              disabled={schedule.isPending || !draft}
              onClick={() => save(draft)}
              className="rounded-control bg-primary-soft px-2 py-1 text-micro font-medium text-primary disabled:opacity-50"
            >
              OK
            </button>
            <button
              type="button"
              disabled={schedule.isPending}
              onClick={() => setEditing(false)}
              aria-label="Annuler"
              className="inline-flex h-6 w-6 items-center justify-center rounded-control text-muted hover:bg-subtle disabled:opacity-50"
            >
              <X className="h-3 w-3" />
            </button>
          </div>
          <button
            type="button"
            disabled={schedule.isPending}
            onClick={() => save(null)}
            className="w-full rounded-control bg-subtle px-2 py-1 text-micro text-muted hover:text-ink disabled:opacity-50"
          >
            {schedule.isPending ? "Enregistrement…" : "Laisser « à préciser »"}
          </button>
          {schedule.isError && (
            <p className="text-micro text-danger">
              Date non enregistrée — réessayez.
            </p>
          )}
        </div>
      ) : (
        <div className="mt-2 space-y-1 text-tiny text-muted">
          <p className="flex items-center gap-1.5">
            <CalendarClock className="h-3 w-3 shrink-0 text-faint" />
            <span className={cn(!delivery.expected_date && "italic")}>
              {delivery.expected_date
                ? formatDate(delivery.expected_date)
                : "Date à préciser"}
            </span>
            <button
              type="button"
              onClick={startEditing}
              title="Modifier la date prévue"
              aria-label={`Modifier la date prévue de ${delivery.reference}`}
              className="ml-auto inline-flex h-5 w-5 items-center justify-center rounded-control text-faint hover:bg-subtle hover:text-ink"
            >
              <Pencil className="h-3 w-3" />
            </button>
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
      )}
    </li>
  );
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
        Programmées au premier encaissement (J+72 h) — date modifiable, ou
        « à préciser ».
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
          {deliveries.map((delivery) => (
            <PlannedDeliveryRow key={delivery.id} delivery={delivery} />
          ))}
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
