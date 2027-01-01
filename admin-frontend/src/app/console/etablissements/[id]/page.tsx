/**
 * Console — fiche d'un établissement.
 *
 * Trois blocs : l'identité (modifiable), les comptes affectés, et la décision de
 * fermer ou rouvrir le site. L'archivage est présenté pour ce qu'il est — un
 * retrait de la sélection, pas une suppression — avec les refus annoncés.
 */
"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Archive, ArchiveRestore, ArrowLeft } from "lucide-react";

import { AgencyForm } from "@/components/agencies/agency-form";
import { MembersPanel } from "@/components/agencies/members-panel";
import { PageHeader } from "@/components/console/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorAlert } from "@/components/ui/error-alert";
import { Modal } from "@/components/ui/modal";
import { LoadingBlock } from "@/components/ui/skeleton";
import {
  useAgenciesAdmin,
  useAgencyAdmin,
  useArchiveAgency,
  useRestoreAgency,
  useUpdateAgency,
} from "@/hooks/useAgenciesAdmin";
import {
  ARCHIVE_BLOCKER_MESSAGES,
  activeAgencyCount,
  archiveBlocker,
} from "@/lib/agencies";
import { handleApiError } from "@/lib/api/client";
import { formatDate } from "@/lib/format";

export default function AgencyDetailPage() {
  const params = useParams<{ id: string }>();
  const agencyId = Number(params.id);
  const { data: agency, isLoading, isError, error, refetch } = useAgencyAdmin(
    Number.isFinite(agencyId) ? agencyId : null,
  );
  const list = useAgenciesAdmin();
  const update = useUpdateAgency(agencyId);
  const archive = useArchiveAgency();
  const restore = useRestoreAgency();
  const [confirm, setConfirm] = useState(false);
  const [saved, setSaved] = useState(false);

  if (isError) {
    return (
      <>
        <PageHeader title="Établissement" />
        <ErrorAlert
          message={handleApiError(error).message}
          onRetry={() => void refetch()}
        />
      </>
    );
  }
  if (isLoading || !agency) {
    return <LoadingBlock label="Chargement de l'établissement…" />;
  }

  const active = activeAgencyCount(list.data ?? []);
  const blocker = archiveBlocker(agency, active);
  const failure = update.error ?? archive.error ?? restore.error;

  return (
    <>
      <PageHeader
        title={agency.name}
        description={
          agency.is_archived
            ? "Site archivé : hors sélection à la connexion, aucune donnée supprimée."
            : "Identité du site, comptes qui y travaillent et délégations de portée groupe."
        }
        meta={
          <span className="flex flex-wrap items-center gap-1.5">
            {agency.short_code && (
              <span className="tabular-nums text-tiny text-faint">
                {agency.short_code}
              </span>
            )}
            {agency.is_headquarters && <Badge variant="info">Siège</Badge>}
            {agency.is_archived ? (
              <Badge variant="secondary">Archivé</Badge>
            ) : agency.is_active ? (
              <Badge variant="success">Ouvert</Badge>
            ) : (
              <Badge variant="warning">Fermé</Badge>
            )}
            <span className="text-small text-muted">
              {agency.user_count} compte(s) affecté(s)
            </span>
          </span>
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Link
              href="/console/etablissements"
              className="inline-flex h-10 items-center gap-2 rounded-control border border-line bg-surface px-3 text-body text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              Liste
            </Link>
            {agency.is_archived ? (
              <Button
                variant="secondary"
                loading={restore.isPending}
                onClick={() => restore.mutate(agency.id)}
              >
                {!restore.isPending && (
                  <ArchiveRestore className="h-4 w-4" aria-hidden="true" />
                )}
                Restaurer
              </Button>
            ) : (
              <Button
                variant="destructive"
                disabled={blocker !== null}
                title={
                  blocker
                    ? ARCHIVE_BLOCKER_MESSAGES[blocker]
                    : "Archiver cet établissement"
                }
                onClick={() => setConfirm(true)}
              >
                <Archive className="h-4 w-4" aria-hidden="true" />
                Archiver
              </Button>
            )}
          </div>
        }
      />

      {failure && (
        <p aria-live="polite" className="mb-3 text-body text-danger">
          {handleApiError(failure).message}
        </p>
      )}

      <Card className="mb-4">
        <CardHeader>
          <CardTitle>Références</CardTitle>
        </CardHeader>
        <dl className="grid gap-3 text-body sm:grid-cols-3">
          <div>
            <dt className="text-small text-faint">Code établissement</dt>
            <dd className="tabular-nums text-ink">{agency.short_code ?? "—"}</dd>
          </div>
          <div>
            <dt className="text-small text-faint">Téléphone</dt>
            <dd className="text-ink">{agency.phone ?? "—"}</dd>
          </div>
          <div>
            <dt className="text-small text-faint">E-mail du site</dt>
            <dd className="text-ink">{agency.email ?? "—"}</dd>
          </div>
          <div>
            <dt className="text-small text-faint">NCC / RCCM</dt>
            <dd className="text-ink">
              {[agency.ncc, agency.rccm].filter(Boolean).join(" / ") || "—"}
            </dd>
          </div>
          <div>
            <dt className="text-small text-faint">Créé le</dt>
            <dd className="text-ink">
              {agency.created_at ? formatDate(agency.created_at) : "—"}
            </dd>
          </div>
          <div>
            <dt className="text-small text-faint">Archivé le</dt>
            <dd className="text-ink">
              {agency.archived_at ? formatDate(agency.archived_at) : "—"}
            </dd>
          </div>
        </dl>
      </Card>

      <div className="mb-4" aria-live="polite">
        {saved && <p className="text-small text-success">Identité enregistrée.</p>}
      </div>

      <div className="mb-4">
        <AgencyForm
          agency={agency}
          submitLabel="Enregistrer"
          submitting={update.isPending}
          onSubmit={(payload) =>
            update.mutate(payload, {
              onSuccess: () => {
                setSaved(true);
                setTimeout(() => setSaved(false), 4000);
              },
            })
          }
          onCancel={
            <Link
              href="/console/etablissements"
              className="inline-flex h-10 items-center rounded-control px-3 text-body text-muted hover:bg-subtle hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
            >
              Retour à la liste
            </Link>
          }
        />
      </div>

      <MembersPanel agencyId={agency.id} />

      <Modal
        open={confirm}
        onClose={() => setConfirm(false)}
        title="Archiver cet établissement ?"
        description={agency.name}
        tone="danger"
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setConfirm(false)}>
              Annuler
            </Button>
            <Button
              variant="destructive"
              loading={archive.isPending}
              onClick={() => {
                setConfirm(false);
                archive.mutate(agency.id);
              }}
            >
              Archiver
            </Button>
          </div>
        }
      >
        <p className="text-body text-muted">
          Le site quitte la sélection à la connexion et n&apos;accepte plus de
          nouveaux mouvements. Rien n&apos;est supprimé : la restauration est
          immédiate. Le serveur refuse l&apos;archivage d&apos;un site portant des
          pièces (factures, écritures, mouvements de stock…).
        </p>
      </Modal>
    </>
  );
}
