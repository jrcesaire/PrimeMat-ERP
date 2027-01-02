/**
 * Fenêtres de correction : supprimer, rouvrir, modifier.
 *
 * Les conséquences affichées viennent du serveur, qui exécute la correction
 * puis l'annule : elles sont exactes, pas estimées.
 */
"use client";

import { useState } from "react";
import { Field } from "@/components/ui/field";
import { FormDialog } from "@/components/ui/form-dialog";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { useApplyCorrection, useCorrectionPreview, useEditRecord } from "@/hooks/useCorrections";
import { handleApiError } from "@/lib/api/client";
import {
  canApply,
  describeReport,
  type AccountingMode,
  type CorrectionAction,
  type CorrectionRecord,
  type CorrectionType,
} from "@/lib/corrections";
import { cn } from "@/lib/utils";

const MODES: { key: AccountingMode; label: string; help: string }[] = [
  {
    key: "reverse",
    label: "Annuler par écriture inverse",
    help: "L'écriture d'origine et son annulation restent au journal. Recommandé.",
  },
  {
    key: "erase",
    label: "Tout effacer",
    help: "Les écritures disparaissent et laissent un trou dans la numérotation, difficile à justifier lors d'un contrôle fiscal.",
  },
];

/** Un produit n'a pas d'écriture à lui : le choix porte sur ses usages. */
const PRODUCT_MODES: typeof MODES = [
  {
    key: "reverse",
    label: "Supprimer s'il n'a jamais servi",
    help: "Refusé si un document ou un mouvement de stock l'utilise. Recommandé.",
  },
  {
    key: "erase",
    label: "Tout effacer",
    help: "Son stock et ses mouvements disparaissent. Les documents gardent sa désignation.",
  },
];

interface DialogProps {
  type: CorrectionType;
  record: CorrectionRecord;
  onClose: () => void;
}

export function CorrectionDialog({
  type,
  record,
  action,
  onClose,
  onDone,
}: DialogProps & { action: CorrectionAction; onDone: (action: CorrectionAction) => void }) {
  const [mode, setMode] = useState<AccountingMode>("reverse");
  const [linked, setLinked] = useState(false);
  const [reason, setReason] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const preview = useCorrectionPreview(type.key, record.id, action, mode, linked);
  const apply = useApplyCorrection(type.key, record.id);
  const deleting = action === "delete";
  const modes = type.key === "product" ? PRODUCT_MODES : MODES;
  const lines = preview.data ? describeReport(preview.data) : [];
  // Une fois cochée, l'option reste visible même si plus rien n'est « gardé ».
  const hasLinked = linked || (preview.data?.kept.length ?? 0) > 0;
  const problem = apply.error ?? preview.error;

  return (
    <FormDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`${deleting ? "Supprimer" : "Rouvrir"} « ${record.reference} »`}
      description={
        deleting
          ? `${type.label} : la suppression est définitive.`
          : `${type.label} : la pièce redevient modifiable dans son écran habituel.`
      }
      error={problem ? handleApiError(problem).message : undefined}
      submitLabel={deleting ? "Supprimer" : "Rouvrir"}
      submitOnEnter={false}
      pending={apply.isPending}
      submitDisabled={
        !preview.data || preview.isFetching ||
        (deleting && !canApply(mode, reason, confirmation, record.reference))
      }
      onSubmit={() =>
        apply.mutate(
          { action, accounting: mode, linked, reason, confirmation },
          { onSuccess: () => onDone(action) },
        )
      }
    >
      {deleting && type.accounting && (
        <fieldset className="space-y-2">
          <legend className="mb-1.5 text-body font-medium text-ink">
            {type.key === "product" ? "Utilisation du produit" : "Écritures et stock"}
          </legend>
          {modes.map((option) => (
            <label
              key={option.key}
              className={cn(
                "flex cursor-pointer items-start gap-3 rounded-control border p-3",
                mode === option.key ? "border-primary bg-primary-soft" : "border-line",
              )}
            >
              <input
                type="radio"
                name="accounting"
                className="mt-1 accent-primary"
                checked={mode === option.key}
                onChange={() => setMode(option.key)}
              />
              <span>
                <span className="block text-body font-medium text-ink">{option.label}</span>
                <span className="block text-small text-muted">{option.help}</span>
              </span>
            </label>
          ))}
        </fieldset>
      )}

      {deleting && hasLinked && (
        <label className="flex items-center gap-3 text-body text-ink">
          <Switch checked={linked} onCheckedChange={setLinked} label="Supprimer les pièces liées" />
          Supprimer aussi les pièces nées de celle-ci
        </label>
      )}

      <section aria-live="polite" className="rounded-control bg-subtle p-4">
        <h3 className="text-body font-semibold text-ink">Ce qui va se passer</h3>
        {preview.isFetching ? (
          <p className="mt-2 text-body text-muted">Calcul des conséquences…</p>
        ) : lines.length ? (
          <ul className="mt-2 list-disc space-y-1 pl-5 text-body text-muted">
            {lines.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-body text-muted">
            {preview.error
              ? "Cette correction n'est pas possible en l'état."
              : "Aucune écriture ni aucun stock à corriger."}
          </p>
        )}
      </section>

      <Field
        label="Motif"
        required={deleting && mode === "erase"}
        hint="Gardé dans le journal des corrections."
      >
        {({ id, describedBy }) => (
          <Textarea
            id={id}
            aria-describedby={describedBy}
            rows={2}
            maxLength={500}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        )}
      </Field>

      {deleting && mode === "erase" && (
        <Field label={`Recopiez « ${record.reference} » pour confirmer`} required>
          {({ id }) => (
            <Input
              id={id}
              autoComplete="off"
              value={confirmation}
              onChange={(event) => setConfirmation(event.target.value)}
            />
          )}
        </Field>
      )}
    </FormDialog>
  );
}

export function EditRecordDialog({ type, record, onClose }: DialogProps) {
  const [values, setValues] = useState(() =>
    Object.fromEntries(
      record.fields.map((field) => [
        field.name,
        field.kind === "date" ? String(field.value ?? "").slice(0, 10) : (field.value ?? ""),
      ]),
    ),
  );
  const edit = useEditRecord(type.key, record.id);
  const set = (name: string, value: string | boolean) =>
    setValues((current) => ({ ...current, [name]: value }));

  return (
    <FormDialog
      open
      size="sm"
      onOpenChange={(open) => !open && onClose()}
      title={`Modifier « ${record.reference} »`}
      description={type.label}
      error={edit.error ? handleApiError(edit.error).message : undefined}
      pending={edit.isPending}
      onSubmit={() => edit.mutate({ values }, { onSuccess: onClose })}
    >
      {record.fields.map((field) =>
        field.kind === "boolean" ? (
          <label key={field.name} className="flex items-center gap-3 text-body text-ink">
            <Switch
              checked={values[field.name] === true}
              onCheckedChange={(checked) => set(field.name, checked)}
              label={field.label}
            />
            {field.label}
          </label>
        ) : (
          <Field key={field.name} label={field.label} required={field.required}>
            {({ id }) => (
              <Input
                id={id}
                type={field.kind === "date" ? "date" : "text"}
                inputMode={field.kind === "number" ? "decimal" : undefined}
                value={String(values[field.name])}
                onChange={(event) => set(field.name, event.target.value)}
              />
            )}
          </Field>
        ),
      )}
      {type.accounting && (
        <p className="text-small text-muted">
          Cette modification ne change aucune écriture déjà passée.
        </p>
      )}
    </FormDialog>
  );
}
