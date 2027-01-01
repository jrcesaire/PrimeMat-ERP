/**
 * Tableau des établissements.
 *
 * L'archivage passe par une confirmation explicite qui **rappelle la règle** :
 * un site qui porte des pièces sera refusé par le serveur, autant le dire avant.
 * Le refus serveur reste la seule vérité (le navigateur ne connaît pas les
 * pièces rattachées).
 */
"use client";

import { useState } from "react";
import Link from "next/link";
import { Archive, ArchiveRestore, ChevronRight } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/modal";
import {
  ARCHIVE_BLOCKER_MESSAGES,
  activeAgencyCount,
  archiveBlocker,
} from "@/lib/agencies";
import type { AgencyAdmin } from "@/lib/types";

const HEAD = "px-4 py-2.5 text-micro font-semibold uppercase tracking-wide text-faint";

export function AgencyTable({
  agencies,
  disabledProducts,
  onArchive,
  onRestore,
  busyId,
}: {
  agencies: AgencyAdmin[];
  /** Produits retirés par établissement (`/catalogue/agencies/availability`). */
  disabledProducts?: Record<number, number>;
  onArchive: (id: number) => void;
  onRestore: (id: number) => void;
  busyId: number | null;
}) {
  const [pending, setPending] = useState<AgencyAdmin | null>(null);
  const active = activeAgencyCount(agencies);

  return (
    <>
      <div className="relative overflow-x-auto rounded-card border border-line bg-surface">
        <table className="w-full border-collapse text-left">
          <caption className="sr-only">
            Établissements de l&apos;entreprise, avec leur état et le nombre de
            comptes affectés
          </caption>
          <thead>
            <tr className="border-b border-line">
              <th scope="col" className={HEAD}>
                Établissement
              </th>
              <th scope="col" className={HEAD}>
                État
              </th>
              <th scope="col" className={HEAD}>
                Comptes
              </th>
              <th scope="col" className={HEAD}>
                Produits retirés
              </th>
              <th scope="col" className="px-4 py-2.5">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {agencies.map((agency) => {
              const blocker = archiveBlocker(agency, active);
              return (
                <tr
                  key={agency.id}
                  className="border-b border-line last:border-0 hover:bg-subtle"
                >
                  <td className="px-4 py-3">
                    <div className="flex flex-col gap-0.5">
                      <span className="flex items-center gap-2 text-body font-medium text-ink">
                        {agency.name}
                        {agency.is_headquarters && (
                          <Badge variant="info">Siège</Badge>
                        )}
                      </span>
                      <span className="text-small text-muted">
                        {agency.short_code ? (
                          <span className="mr-2 tabular-nums text-tiny text-faint">
                            {agency.short_code}
                          </span>
                        ) : null}
                        {[agency.phone, agency.email].filter(Boolean).join(" · ") ||
                          "Aucun contact renseigné"}
                      </span>
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1">
                      {agency.is_archived ? (
                        <Badge variant="secondary">Archivé</Badge>
                      ) : agency.is_active ? (
                        <Badge variant="success">Ouvert</Badge>
                      ) : (
                        <Badge variant="warning">Fermé</Badge>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-body tabular-nums text-ink">
                    {agency.user_count}
                  </td>
                  <td className="px-4 py-3 text-body tabular-nums">
                    {disabledProducts === undefined ? (
                      <span className="text-faint">—</span>
                    ) : (disabledProducts[agency.id] ?? 0) === 0 ? (
                      <span className="text-muted">Tout vendable</span>
                    ) : (
                      <span className="font-medium text-warning">
                        {disabledProducts[agency.id]}
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center justify-end gap-1">
                      {agency.is_archived ? (
                        <Button
                          variant="secondary"
                          size="sm"
                          loading={busyId === agency.id}
                          onClick={() => onRestore(agency.id)}
                        >
                          {busyId !== agency.id && (
                            <ArchiveRestore className="h-4 w-4" aria-hidden="true" />
                          )}
                          Restaurer
                        </Button>
                      ) : (
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={blocker !== null}
                          title={
                            blocker
                              ? ARCHIVE_BLOCKER_MESSAGES[blocker]
                              : "Archiver cet établissement"
                          }
                          onClick={() => setPending(agency)}
                        >
                          <Archive className="h-4 w-4" aria-hidden="true" />
                          Archiver
                        </Button>
                      )}
                      <Link
                        href={`/console/etablissements/${agency.id}`}
                        className="inline-flex h-8 items-center gap-1 rounded-control px-2 text-small text-muted hover:bg-neutral-soft hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
                      >
                        Ouvrir
                        <ChevronRight className="h-4 w-4" aria-hidden="true" />
                      </Link>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <Modal
        open={pending !== null}
        onClose={() => setPending(null)}
        title="Archiver cet établissement ?"
        description={pending?.name}
        tone="danger"
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setPending(null)}>
              Annuler
            </Button>
            <Button
              variant="destructive"
              loading={busyId === pending?.id}
              onClick={() => {
                const target = pending;
                setPending(null);
                if (target) onArchive(target.id);
              }}
            >
              Archiver
            </Button>
          </div>
        }
      >
        <ul className="flex list-disc flex-col gap-1.5 pl-5 text-body text-muted">
          <li>Le site disparaît de la sélection à la connexion.</li>
          <li>Les comptes affectés ne peuvent plus y entrer.</li>
          <li>Aucune donnée n&apos;est supprimée : le site est restaurable.</li>
          <li>
            Le serveur refuse l&apos;archivage d&apos;un site portant des pièces
            (factures, écritures, mouvements de stock…).
          </li>
        </ul>
      </Modal>
    </>
  );
}
