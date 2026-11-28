/**
 * Relances des impayés (lot L5).
 *
 * La liste vient de `/invoicing/dunning/queue` : elle contient **une ligne par
 * facture et par palier à notifier**, déjà filtrée côté serveur (brouillons,
 * factures soldées et paliers déjà relancés exclus). L'écran ne décide donc
 * rien et se contente de rendre la file exploitable :
 *
 * - trier et rechercher (client : la file reste courte, une page suffit) ;
 * - relancer sur WhatsApp / e-mail via le dialogue de diffusion de L3 ;
 * - marquer une relance faite hors ERP (« appelé, il paie vendredi »).
 */
"use client";

import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, FileText, MessageCircle } from "lucide-react";

import { SendDocumentDialog } from "@/components/documents/send-document-dialog";
import { RowActions } from "@/components/shared/row-actions";
import { Card } from "@/components/ui/card";
import { EntityTable, type EntityColumn } from "@/components/ui/entity-table";
import { PageHeader } from "@/components/ui/page-header";
import {
  useDunningQueue,
  useDunningSettings,
  useMarkContacted,
  type DunningCandidate,
} from "@/hooks/useDunning";
import { printInvoice } from "@/lib/api/pdf";
import { NO_SORT, sortRows, type SortState } from "@/lib/table";
import { formatCurrency, formatDate } from "@/lib/utils";

/** Couleurs des tranches d'ancienneté — l'œil doit voir l'urgence. */
const BUCKET_TONES: Record<string, string> = {
  "0-30": "bg-warning-soft text-warning",
  "31-60": "bg-warning-soft text-warning",
  "61-90": "bg-danger-soft text-danger",
  "90+": "bg-danger-soft text-danger",
};

const CHANNEL_LABEL: Record<string, string> = {
  queue: "File d'actions (validation manuelle)",
  email: "E-mail automatique",
  whatsapp_cloud: "WhatsApp automatique",
};

export default function DunningPage() {
  const router = useRouter();
  const { data: candidates = [], isLoading, isError } = useDunningQueue();
  const { data: settings } = useDunningSettings();
  const markContacted = useMarkContacted();

  const [sort, setSort] = useState<SortState>(NO_SORT);
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sendTarget, setSendTarget] = useState<DunningCandidate | null>(null);

  // Recherche et tri locaux : la file est bornée par nature (une ligne par
  // facture et par palier), une requête serveur n'apporterait rien.
  const rows = useMemo(() => {
    const term = search.trim().toLowerCase();
    const filtered = term
      ? candidates.filter((candidate) => candidate.reference.toLowerCase().includes(term))
      : candidates;
    return sortRows(filtered, sort, (candidate, key) => {
      switch (key) {
        case "due_date":
          return candidate.due_date;
        case "days_overdue":
          return candidate.days_overdue;
        case "amount_due":
          return candidate.amount_due;
        case "level":
          return candidate.level;
        default:
          return candidate.reference;
      }
    });
  }, [candidates, search, sort]);

  const totalDue = candidates.reduce((sum, candidate) => sum + candidate.amount_due, 0);

  const handleMark = async (candidate: DunningCandidate) => {
    setError(null);
    try {
      await markContacted.mutateAsync({ invoiceId: candidate.invoice_id });
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      setError(
        typeof detail === "string" ? detail : "Impossible d'enregistrer la relance.",
      );
    }
  };

  const columns: EntityColumn<DunningCandidate>[] = [
    {
      key: "reference",
      header: "Facture",
      sortable: true,
      render: (candidate) => (
        <div className="min-w-0">
          <p className="font-medium text-ink">{candidate.reference}</p>
          <p className="truncate text-tiny text-muted">
            {candidate.partner_name ?? "—"}
          </p>
        </div>
      ),
    },
    {
      key: "due_date",
      header: "Échéance",
      sortable: true,
      render: (candidate) => (
        <span className="whitespace-nowrap">{formatDate(candidate.due_date)}</span>
      ),
    },
    {
      key: "days_overdue",
      header: "Retard",
      align: "right",
      sortable: true,
      render: (candidate) => (
        <span className="tabular-nums font-medium text-ink">
          {candidate.days_overdue} j
        </span>
      ),
    },
    {
      key: "bucket",
      header: "Ancienneté",
      render: (candidate) => (
        <span
          className={`inline-flex rounded-chip px-2 py-0.5 text-micro font-medium ${
            BUCKET_TONES[candidate.bucket] ?? "bg-subtle text-muted"
          }`}
        >
          {candidate.bucket}
        </span>
      ),
    },
    {
      key: "amount_due",
      header: "Reste dû",
      align: "right",
      sortable: true,
      render: (candidate) => (
        <span className="tabular-nums font-semibold text-ink">
          {formatCurrency(candidate.amount_due)}
        </span>
      ),
    },
    {
      key: "level",
      header: "Palier",
      align: "right",
      sortable: true,
      render: (candidate) => (
        <span className="tabular-nums text-muted">J+{candidate.level}</span>
      ),
    },
    {
      key: "last_sent_on",
      header: "Dernière relance",
      render: (candidate) =>
        candidate.last_sent_on ? (
          <span className="whitespace-nowrap text-small text-muted">
            {formatDate(candidate.last_sent_on)} (J+{candidate.sent_level})
          </span>
        ) : (
          <span className="text-tiny text-faint">jamais</span>
        ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Relances impayés"
        subtitle="Factures échues à relancer aujourd'hui — une ligne par palier non encore notifié."
      />

      <div className="flex flex-wrap items-center gap-3">
        <Card className="flex items-center gap-4 px-4 py-2.5">
          <div>
            <p className="text-micro uppercase tracking-[0.08em] text-muted">À relancer</p>
            <p className="text-title font-semibold tabular-nums text-ink">
              {candidates.length}
            </p>
          </div>
          <div className="h-8 w-px bg-line" />
          <div>
            <p className="text-micro uppercase tracking-[0.08em] text-muted">
              Encours concerné
            </p>
            <p className="text-title font-semibold tabular-nums text-ink">
              {formatCurrency(totalDue)}
            </p>
          </div>
        </Card>

        {settings && (
          <p className="text-small text-muted">
            Paliers{" "}
            <span className="font-medium text-ink">J+{settings.levels.join(" / J+")}</span>
            {" · "}
            {CHANNEL_LABEL[settings.channel] ?? settings.channel}
            {!settings.enabled && " · relances désactivées"}
          </p>
        )}
      </div>

      {error && (
        <div className="rounded-control bg-danger-soft px-4 py-2 text-body text-danger">{error}</div>
      )}

      {isError && (
        <div className="rounded-control bg-danger-soft px-4 py-2 text-body text-danger">
          Impossible de charger la file de relances.
        </div>
      )}

      <EntityTable
        columns={columns}
        rows={rows}
        rowKey={(candidate) => `${candidate.invoice_id}-${candidate.level}`}
        loading={isLoading}
        emptyLabel="Aucune facture à relancer aujourd'hui."
        sort={sort}
        onSortChange={setSort}
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Rechercher une facture…"
        total={rows.length}
        rowActions={(candidate) => (
          <RowActions
            actions={[
              {
                key: "send",
                label: "Relancer sur WhatsApp / e-mail",
                icon: <MessageCircle className="h-4 w-4" />,
                onSelect: () => setSendTarget(candidate),
              },
              {
                key: "mark",
                label: "Marquer relancée",
                icon: <CheckCircle2 className="h-4 w-4" />,
                onSelect: () => handleMark(candidate),
              },
              {
                key: "open",
                label: "Ouvrir la facture",
                icon: <FileText className="h-4 w-4" />,
                onSelect: () =>
                  router.push(`/dashboard/invoicing/${candidate.invoice_id}`),
                separatorBefore: true,
              },
            ]}
          />
        )}
      />

      {sendTarget && (
        <SendDocumentDialog
          open
          onClose={() => setSendTarget(null)}
          documentId={sendTarget.invoice_id}
          reference={sendTarget.reference}
          docType="invoice"
          phone={sendTarget.partner_phone}
          email={sendTarget.partner_email}
          onDownload={() => printInvoice(sendTarget.invoice_id)}
        />
      )}
    </div>
  );
}

