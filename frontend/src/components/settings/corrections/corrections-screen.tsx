/**
 * Paramètres › Corrections : retrouver n'importe quelle pièce de l'entreprise,
 * la supprimer, la rouvrir ou la modifier. Réservé au superadministrateur.
 */
"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { LockOpen, Pencil, Trash2, X } from "lucide-react";
import {
  CorrectionDialog,
  EditRecordDialog,
} from "@/components/settings/corrections/correction-dialogs";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EntityTable, type EntityColumn } from "@/components/ui/entity-table";
import { Notice } from "@/components/ui/notice";
import { Select } from "@/components/ui/select";
import { Tabs } from "@/components/ui/tabs";
import { useCurrentUser } from "@/hooks/useAuth";
import { useCorrectionLog, useCorrectionRecords, useCorrectionTypes } from "@/hooks/useCorrections";
import { handleApiError } from "@/lib/api/client";
import {
  correctionStatus,
  groupTypes,
  type CorrectionAction,
  type CorrectionRecord,
  type CorrectionTrace,
  type CorrectionType,
} from "@/lib/corrections";
import { formatDate, formatNumber } from "@/lib/utils";

const PAGE = 25;
const VERBS: Record<CorrectionTrace["action"], string> = {
  deleted: "Suppression",
  reopened: "Réouverture",
  edited: "Modification",
};

type Open = { record: CorrectionRecord; action: CorrectionAction | "edit" } | null;

export function CorrectionsScreen() {
  const { data: user } = useCurrentUser();
  const { data: types, error } = useCorrectionTypes(user?.is_superuser === true);
  const [view, setView] = useState<"records" | "log">("records");

  if (user && !user.is_superuser) {
    return <Notice tone="danger">Cet écran est réservé au superadministrateur.</Notice>;
  }
  if (error) return <Notice tone="danger">{handleApiError(error).message}</Notice>;
  if (!types) return <p className="text-body text-muted">Chargement…</p>;
  return (
    <div className="space-y-4">
      <Tabs
        items={[
          { key: "records", label: "Corriger une pièce" },
          { key: "log", label: "Journal des corrections" },
        ]}
        value={view}
        onChange={setView}
      />
      {view === "records" ? <Records types={types} /> : <Log />}
    </div>
  );
}

function Records({ types }: { types: CorrectionType[] }) {
  const params = useSearchParams();
  const [kind, setKind] = useState(
    () => types.find((type) => type.key === params.get("type"))?.key ?? types[0].key,
  );
  // Ouvert depuis une pièce : elle seule est affichée.
  const [only, setOnly] = useState<number | undefined>(Number(params.get("id")) || undefined);
  const [text, setText] = useState("");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<Open>(null);
  const [done, setDone] = useState<{ text: string; href: string | null } | null>(null);
  const [search, setSearch] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setSearch(text.trim()), 300);
    return () => clearTimeout(timer);
  }, [text]);
  const type = types.find((item) => item.key === kind) as CorrectionType;
  const records = useCorrectionRecords(
    kind,
    { search, id: only, skip: (page - 1) * PAGE, limit: PAGE },
    true,
  );

  const columns: EntityColumn<CorrectionRecord>[] = [
    {
      key: "reference",
      header: "Pièce",
      render: (row) => (
        <>
          <span className="font-medium text-ink">{row.reference}</span>
          {row.partner && <span className="block text-small text-muted">{row.partner}</span>}
        </>
      ),
    },
    { key: "date", header: "Date", render: (row) => formatDate(row.date) },
    {
      key: "amount",
      header: "Montant ou quantité",
      align: "right",
      render: (row) => (row.amount === null ? "—" : formatNumber(row.amount, 2)),
    },
    {
      key: "status",
      header: "État",
      render: (row) =>
        row.status ? <Badge variant="neutral">{correctionStatus(row.status)}</Badge> : "—",
    },
  ];

  return (
    <div className="space-y-4">
      {done && (
        <Notice tone="success">
          {done.text}{" "}
          {done.href && (
            <Link href={done.href} className="font-medium underline">
              Ouvrir pour corriger
            </Link>
          )}
        </Notice>
      )}
      <EntityTable
        columns={columns}
        rows={records.data?.items ?? []}
        rowKey={(row) => row.id}
        loading={records.isLoading}
        error={records.error ? handleApiError(records.error).message : null}
        emptyLabel="Aucune pièce de ce type."
        search={text}
        onSearchChange={(value) => {
          setText(value);
          setPage(1);
        }}
        searchPlaceholder="Référence, nom ou tiers…"
        toolbar={
          <>
            {only !== undefined && (
              <Button variant="outline" onClick={() => setOnly(undefined)} className="gap-1.5">
                <X className="h-4 w-4" />
                Voir toutes les pièces
              </Button>
            )}
            <Select
              aria-label="Type de pièce"
              className="w-60"
              value={kind}
              onChange={(event) => {
                setKind(event.target.value);
                setOnly(undefined);
                setPage(1);
                setDone(null);
              }}
            >
              {groupTypes(types).map(([group, items]) => (
                <optgroup key={group} label={group}>
                  {items.map((item) => (
                    <option key={item.key} value={item.key}>
                      {item.label}
                    </option>
                  ))}
                </optgroup>
              ))}
            </Select>
          </>
        }
        rowActions={(row) => (
          <div className="flex justify-end gap-1">
            {type.can_edit && (
              <Button
                variant="ghost"
                size="icon"
                title="Modifier"
                aria-label={`Modifier ${row.reference}`}
                onClick={() => setOpen({ record: row, action: "edit" })}
              >
                <Pencil className="h-4 w-4" />
              </Button>
            )}
            {row.can_reopen && (
              <Button
                variant="ghost"
                size="icon"
                title="Rouvrir pour corriger"
                aria-label={`Rouvrir ${row.reference}`}
                onClick={() => setOpen({ record: row, action: "reopen" })}
              >
                <LockOpen className="h-4 w-4" />
              </Button>
            )}
            <Button
              variant="ghost"
              size="icon"
              title="Supprimer"
              aria-label={`Supprimer ${row.reference}`}
              className="text-danger"
              onClick={() => setOpen({ record: row, action: "delete" })}
            >
              <Trash2 className="h-4 w-4" />
            </Button>
          </div>
        )}
        page={page}
        pageCount={Math.max(Math.ceil((records.data?.total ?? 0) / PAGE), 1)}
        total={records.data?.total ?? 0}
        onPageChange={setPage}
      />

      {open?.action === "edit" && (
        <EditRecordDialog type={type} record={open.record} onClose={() => setOpen(null)} />
      )}
      {open && open.action !== "edit" && (
        <CorrectionDialog
          type={type}
          record={open.record}
          action={open.action}
          onClose={() => setOpen(null)}
          onDone={(action) => {
            setDone({
              text: `« ${open.record.reference} » : ${action === "delete" ? "suppression faite." : "de nouveau modifiable."}`,
              href: action === "reopen" ? open.record.href : null,
            });
            setOpen(null);
          }}
        />
      )}
    </div>
  );
}

function Log() {
  const { data, isLoading, error } = useCorrectionLog(true);
  const columns: EntityColumn<CorrectionTrace>[] = [
    {
      key: "created_at",
      header: "Date",
      render: (row) => new Date(`${row.created_at}Z`).toLocaleString("fr-FR"),
    },
    { key: "user", header: "Par", render: (row) => row.user ?? "—" },
    {
      key: "action",
      header: "Correction",
      render: (row) => (
        <>
          <span className="text-ink">
            {VERBS[row.action]} — {row.label.toLowerCase()} {row.reference}
          </span>
          {row.erased && (
            <Badge variant="destructive" className="ml-2">
              Écritures effacées
            </Badge>
          )}
          {row.removed.length > 1 && (
            <span className="block text-small text-muted">
              Avec : {row.removed.slice(1).map((piece) => piece.reference).join(", ")}
            </span>
          )}
        </>
      ),
    },
    { key: "reason", header: "Motif", render: (row) => row.reason ?? "—" },
  ];
  return (
    <EntityTable
      columns={columns}
      rows={data ?? []}
      rowKey={(row) => row.id}
      loading={isLoading}
      error={error ? handleApiError(error).message : null}
      emptyLabel="Aucune correction pour l'instant."
    />
  );
}
