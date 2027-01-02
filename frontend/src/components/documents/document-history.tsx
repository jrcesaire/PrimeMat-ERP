/**
 * Volet « Historique » d'un document commercial : qui a fait quoi, quand,
 * avec le détail avant → après, et les notes internes de l'équipe.
 */
"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, MessageSquarePlus, ShieldAlert } from "lucide-react";

import { Button, buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Notice } from "@/components/ui/notice";
import { Textarea } from "@/components/ui/textarea";
import { useCurrentUser } from "@/hooks/useAuth";
import { useAddHistoryNote, useDocumentHistory } from "@/hooks/useDocumentHistory";
import {
  authorInitial,
  authorLabel,
  formatHistoryValue,
  groupByDay,
  historyTime,
  isEmptyDiff,
  type HistoryChange,
  type HistoryDiff,
  type HistoryEntry,
  type HistoryKind,
} from "@/lib/document-history";
import { cn } from "@/lib/utils";

const PAGE = 100;

function Change({ change, currency }: { change: HistoryChange; currency: string }) {
  return (
    <li className="break-words">
      <span className="text-muted">{change.label} : </span>
      <span className="text-muted">
        {formatHistoryValue(change.old, change.type, currency)}
      </span>
      <ArrowRight className="mx-1 inline h-3 w-3 text-faint" aria-hidden />
      <span className="sr-only"> devient </span>
      <span className="font-medium text-ink">
        {formatHistoryValue(change.new, change.type, currency)}
      </span>
    </li>
  );
}

function Diff({ diff, currency }: { diff: HistoryDiff; currency: string }) {
  if (isEmptyDiff(diff)) {
    return <p className="text-small text-muted">Contenu finalement inchangé.</p>;
  }
  return (
    <ul className="space-y-1 text-small">
      {diff.lines.map((line, index) => (
        <li key={index} className="break-words">
          <span className="font-medium text-ink">{line.name}</span>
          {line.op === "changed" ? (
            <ul className="ml-3 border-l border-line pl-2">
              {line.changes.map((change) => (
                <Change key={change.label} change={change} currency={currency} />
              ))}
            </ul>
          ) : (
            <span className={line.op === "added" ? "text-success" : "text-danger"}>
              {line.op === "added" ? " ajouté" : " retiré"}
              <span className="text-muted">
                {" "}
                ({formatHistoryValue(line.quantity, "number", currency)}
                {line.unit ? ` ${line.unit}` : ""} ×{" "}
                {formatHistoryValue(line.unit_price, "money", currency)})
              </span>
            </span>
          )}
        </li>
      ))}
      {diff.reordered && <li className="text-muted">Ordre des lignes modifié</li>}
      {diff.changes.map((change) => (
        <Change key={change.label} change={change} currency={currency} />
      ))}
    </ul>
  );
}

function Entry({ entry, currency }: { entry: HistoryEntry; currency: string }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="flex gap-3">
      <span
        aria-hidden
        className={cn(
          "flex h-8 w-8 shrink-0 items-center justify-center rounded-control text-small font-semibold",
          entry.author.kind === "client"
            ? "bg-success-soft text-success"
            : entry.author.kind === "user"
              ? "bg-info-soft text-info"
              : "bg-neutral-soft text-muted",
        )}
      >
        {authorInitial(entry.author)}
      </span>
      <div className="min-w-0 flex-1 space-y-1">
        <p className="break-words text-body text-muted">
          <span className="font-semibold text-ink">{authorLabel(entry.author)}</span>{" "}
          {entry.title}
          <time dateTime={entry.at} className="ml-1.5 whitespace-nowrap text-small">
            · {historyTime(entry.at)}
          </time>
        </p>
        {entry.details.length > 0 && (
          <ul className="text-small">
            {entry.details.map((detail) => (
              <li key={detail.label} className="break-words">
                <span className="text-muted">{detail.label} : </span>
                <span className="text-ink">
                  {formatHistoryValue(detail.value, detail.type, currency)}
                </span>
              </li>
            ))}
          </ul>
        )}
        {entry.note && (
          <p className="whitespace-pre-wrap break-words rounded-control border border-warning/35 bg-warning-soft px-3 py-2 text-body text-ink">
            {entry.note}
          </p>
        )}
        {(entry.event === "updated" || entry.changes.length > 0) && <Diff diff={entry} currency={currency} />}
        {entry.steps.length > 0 && (
          <>
            <button
              type="button"
              aria-expanded={open}
              onClick={() => setOpen(!open)}
              className="text-small font-medium text-primary hover:underline"
            >
              {open ? "Masquer le détail" : `Voir les ${entry.steps.length} enregistrements`}
            </button>
            {open && (
              <ol className="space-y-2 border-l border-line pl-3">
                {entry.steps.map((step) => (
                  <li key={step.at}>
                    <p className="text-small font-medium text-muted">{historyTime(step.at)}</p>
                    <Diff diff={step} currency={currency} />
                  </li>
                ))}
              </ol>
            )}
          </>
        )}
      </div>
    </li>
  );
}

interface PanelProps {
  kind: HistoryKind;
  /** `null` : document pas encore enregistré, le volet est présent mais vide. */
  id: number | null;
  /** Horodatage de la dernière lecture du document : relance le volet. */
  version?: number;
  className?: string;
}

export function DocumentHistoryPanel({ id, className, ...props }: PanelProps) {
  if (id) return <SavedHistory id={id} className={className} {...props} />;
  return (
    <Card
      role="region"
      aria-label="Historique"
      className={cn("flex min-w-0 flex-col p-0", className)}
    >
      <h2 className="border-b border-line px-4 py-3 text-title font-semibold text-ink">
        Historique
      </h2>
      <p className="px-4 py-6 text-body text-muted">
        Aucune action pour l&apos;instant. L&apos;historique commence au premier
        enregistrement.
      </p>
    </Card>
  );
}

function SavedHistory({ kind, id, version = 0, className }: PanelProps & { id: number }) {
  const [limit, setLimit] = useState(PAGE);
  const [writing, setWriting] = useState(false);
  const [text, setText] = useState("");
  const { data, isLoading, isError, isFetching, refetch } = useDocumentHistory(
    kind, id, limit, version,
  );
  const addNote = useAddHistoryNote(kind, id);
  const { data: user } = useCurrentUser();

  const save = () =>
    addNote.mutate(text.trim(), {
      onSuccess: () => {
        setText("");
        setWriting(false);
      },
    });

  return (
    <Card
      role="region"
      aria-label="Historique"
      className={cn("flex min-w-0 flex-col p-0", className)}
    >
      <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
        <h2 className="text-title font-semibold text-ink">Historique</h2>
        {!writing && (
          <div className="flex flex-wrap justify-end gap-2">
            {user?.is_superuser && (
              <Link
                href={`/dashboard/settings/corrections?type=${kind}&id=${id}`}
                className={buttonVariants({ variant: "outline", size: "sm", className: "gap-1.5" })}
              >
                <ShieldAlert className="h-4 w-4" />
                Corriger
              </Link>
            )}
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="gap-1.5"
              onClick={() => setWriting(true)}
            >
              <MessageSquarePlus className="h-4 w-4" />
              Ajouter une note
            </Button>
          </div>
        )}
      </div>

      {writing && (
        <div className="space-y-2 border-b border-line px-4 py-3">
          <label htmlFor={`note-${kind}-${id}`} className="text-small text-muted">
            Note interne, visible par l&apos;équipe uniquement. Elle ne pourra pas être modifiée.
          </label>
          <Textarea
            id={`note-${kind}-${id}`}
            autoFocus
            rows={3}
            maxLength={2000}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          {addNote.isError && (
            <Notice tone="danger">La note n&apos;a pas été enregistrée. Réessayez.</Notice>
          )}
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={addNote.isPending}
              onClick={() => setWriting(false)}
            >
              Annuler
            </Button>
            <Button
              type="button"
              size="sm"
              loading={addNote.isPending}
              disabled={!text.trim()}
              onClick={save}
            >
              Enregistrer la note
            </Button>
          </div>
        </div>
      )}

      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4">
        {isLoading && <p className="text-body text-muted">Chargement…</p>}
        {isError && !data && (
          <div className="space-y-2">
            <p className="text-body text-danger">L&apos;historique n&apos;a pas pu être chargé.</p>
            <Button type="button" variant="outline" size="sm" onClick={() => void refetch()}>
              Réessayer
            </Button>
          </div>
        )}
        {groupByDay(data?.entries ?? []).map(({ day, entries }) => (
          <section key={day} aria-label={day} className="space-y-4">
            <h3 className="flex items-center gap-3 text-small font-medium text-muted before:h-px before:flex-1 before:bg-line after:h-px after:flex-1 after:bg-line">
              {day}
            </h3>
            <ul className="space-y-4">
              {entries.map((entry) => (
                <Entry key={entry.id} entry={entry} currency={data?.currency ?? "XOF"} />
              ))}
            </ul>
          </section>
        ))}
        {data?.has_more && limit < 2000 && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="w-full"
            loading={isFetching}
            onClick={() => setLimit(Math.min(limit * 2, 2000))}
          >
            Afficher plus
          </Button>
        )}
      </div>
    </Card>
  );
}
