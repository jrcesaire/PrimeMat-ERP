/**
 * Choix du modèle d'impression des documents, avec son aperçu sur le côté.
 *
 * La clé enregistrée (`modele_1`, `modele_2`…) est **stable** : le libellé
 * affiché peut évoluer sans invalider les réglages existants. La liste vient du
 * serveur, seule source de vérité des modèles disponibles.
 *
 * Le modèle choisi ne se limite pas aux factures : il porte aussi le **socle**
 * (l'identité graphique) des devis, commandes, bons de livraison et reçus.
 * Un modèle dessiné dans l'éditeur ne sert qu'aux devis ; les autres documents
 * suivent alors le modèle fourni qui lui est associé.
 */
"use client";

import { useState } from "react";
import Link from "next/link";
import { Copy, Pencil, Plus, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { confirmDeleteOptions, useConfirm } from "@/components/ui/confirm";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { useDeleteTemplate } from "@/hooks/useDocumentDesign";
import {
  useInvoiceTemplates,
  useSavedInvoiceTemplate,
  useSaveInvoiceTemplate,
  useTemplatePreview,
  type InvoiceTemplate,
} from "@/hooks/useInvoiceTemplates";
import { serverMessage } from "@/lib/expenses";
import { cn } from "@/lib/utils";

const EDITOR = "/dashboard/settings/documents/modeles";

export function InvoiceTemplateCard() {
  const list = useInvoiceTemplates();
  const current = useSavedInvoiceTemplate();
  const save = useSaveInvoiceTemplate();
  const [choice, setChoice] = useState<string | null>(null);

  const templates = list.data?.templates ?? [];
  const known = (key?: string | null) => templates.find((t) => t.value === key);
  // Une clé inconnue s'imprime avec le modèle par défaut, comme côté serveur.
  const used = known(current.data) ?? known(list.data?.default);
  const selected = known(choice) ?? used;
  const ready = list.isSuccess && current.isSuccess;

  return (
    <Card className="p-5">
      <div className="flex flex-col gap-6 xl:flex-row xl:items-start">
        <div className="min-w-0 flex-1">
          <h2 className="text-title font-semibold text-ink">Modèle de document</h2>
          <p className="mt-1 text-small text-muted">
            Choisissez un modèle pour voir son aperçu. Une fois enregistré, il sert à
            imprimer <strong>tous les documents</strong> : factures, devis, commandes,
            bons de livraison et reçus. Un modèle que vous créez sert aux devis.
          </p>
          <Link
            href={`${EDITOR}/vierge`}
            className={cn(buttonVariants({ variant: "outline", size: "sm" }), "mt-3")}
          >
            <Plus className="h-4 w-4" aria-hidden="true" /> Nouveau modèle
          </Link>

          {list.isError || current.isError ? (
            <div className="mt-4 space-y-3">
              <p role="alert" className="text-body text-danger">
                Impossible de charger les modèles de document.
              </p>
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  void list.refetch();
                  void current.refetch();
                }}
              >
                Réessayer
              </Button>
            </div>
          ) : !ready ? (
            <div className="mt-4 space-y-2" aria-busy="true">
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
            </div>
          ) : (
            <>
              <fieldset className="mt-4 space-y-2">
                <legend className="sr-only">Modèle de document</legend>
                {templates.map((template) => {
                  const active = template.value === selected?.value;
                  return (
                    <label
                      key={template.value}
                      className={cn(
                        "flex cursor-pointer items-start gap-3 rounded-control border p-3 transition-colors",
                        active ? "border-primary bg-primary-soft" : "border-line hover:bg-subtle",
                      )}
                    >
                      <input
                        type="radio"
                        name="invoice-template"
                        className="mt-0.5 h-4 w-4 shrink-0 accent-primary"
                        checked={active}
                        onChange={() => {
                          setChoice(template.value);
                          save.reset();
                        }}
                      />
                      <span className="min-w-0">
                        <span className="flex flex-wrap items-center gap-2 text-body font-medium text-ink">
                          {template.label}
                          {template.value === used?.value && <Badge variant="success">Utilisé</Badge>}
                        </span>
                        {template.description && (
                          <span className="block text-small text-muted">{template.description}</span>
                        )}
                      </span>
                    </label>
                  );
                })}
              </fieldset>

              <div className="mt-4 flex flex-wrap items-center gap-3">
                <Button
                  size="sm"
                  loading={save.isPending}
                  disabled={!selected || selected.value === used?.value}
                  onClick={() => selected && save.mutate(selected.value)}
                >
                  Enregistrer
                </Button>
                <span role="status" className="text-small text-muted">
                  {save.isSuccess && "Modèle enregistré : il sert dès la prochaine impression."}
                  {save.isError && (
                    <span className="text-danger">
                      Le modèle n&apos;a pas été enregistré. Réessayez.
                    </span>
                  )}
                </span>
              </div>
              {selected && (
                <TemplateActions
                  key={selected.value}
                  template={selected}
                  inUse={selected.value === used?.value}
                  onDeleted={() => setChoice(null)}
                />
              )}
            </>
          )}
        </div>

        {ready && selected && <TemplatePreview template={selected} />}
      </div>
    </Card>
  );
}

/** Modifier, copier ou supprimer le modèle choisi. Les modèles fournis se copient. */
function TemplateActions({
  template,
  inUse,
  onDeleted,
}: {
  template: InvoiceTemplate;
  inUse: boolean;
  onDeleted: () => void;
}) {
  const confirm = useConfirm();
  const remove = useDeleteTemplate();
  const link = buttonVariants({ variant: "outline", size: "sm" });

  if (!template.custom) {
    return (
      <div className="mt-4 border-t border-line pt-4">
        <Link href={`${EDITOR}/${template.value}`} className={link}>
          <Copy className="h-4 w-4" aria-hidden="true" /> Modifier une copie
        </Link>
      </div>
    );
  }
  return (
    <div className="mt-4 space-y-2 border-t border-line pt-4">
      <div className="flex flex-wrap gap-2">
        <Link href={`${EDITOR}/${template.value}`} className={link}>
          <Pencil className="h-4 w-4" aria-hidden="true" /> Modifier
        </Link>
        <Button
          size="sm"
          variant="outline"
          disabled={inUse}
          loading={remove.isPending}
          onClick={async () => {
            const { confirmed } = await confirm(confirmDeleteOptions(template.label));
            if (confirmed) remove.mutate(template.value, { onSuccess: onDeleted });
          }}
        >
          <Trash2 className="h-4 w-4" aria-hidden="true" /> Supprimer
        </Button>
      </div>
      {inUse && (
        <p className="text-small text-muted">
          Ce modèle est utilisé : choisissez-en un autre avant de le supprimer.
        </p>
      )}
      {remove.isError && (
        <p role="alert" className="text-small text-danger">
          {serverMessage(remove.error, "Le modèle n'a pas été supprimé. Réessayez.")}
        </p>
      )}
    </div>
  );
}

/** Première page d'un devis d'exemple, agrandie au clic. */
function TemplatePreview({ template }: { template: InvoiceTemplate }) {
  const preview = useTemplatePreview(template.value);
  const [enlarged, setEnlarged] = useState(false);
  const alt = `Devis d'exemple imprimé avec ${template.label}`;

  return (
    <div className="w-full max-w-[440px] shrink-0 xl:w-[380px] 2xl:w-[440px]">
      <h3 className="text-body font-semibold text-ink">Aperçu : {template.label}</h3>
      <p className="text-small text-muted">Devis d&apos;exemple. Cliquez pour agrandir.</p>

      <div className="mt-3 aspect-[210/297] overflow-hidden rounded-card border border-line bg-surface">
        {preview.url ? (
          <button
            type="button"
            onClick={() => setEnlarged(true)}
            aria-label={`Agrandir l'aperçu : ${template.label}`}
            className="block h-full w-full cursor-zoom-in focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary"
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={preview.url} alt={alt} className="h-full w-full object-contain object-top" />
          </button>
        ) : preview.isError && !preview.isFetching ? (
          <div className="flex h-full flex-col items-center justify-center gap-3 bg-subtle p-6 text-center">
            <p role="alert" className="text-body text-muted">
              L&apos;aperçu n&apos;a pas pu être préparé.
            </p>
            <Button size="sm" variant="outline" onClick={() => void preview.refetch()}>
              Réessayer
            </Button>
          </div>
        ) : (
          <div role="status" className="h-full">
            <Skeleton className="h-full w-full rounded-none" />
            <span className="sr-only">Préparation de l&apos;aperçu…</span>
          </div>
        )}
      </div>

      <Dialog open={enlarged && Boolean(preview.url)} onOpenChange={setEnlarged}>
        <DialogContent className="max-w-4xl">
          <div className="pr-8">
            <DialogTitle>{template.label}</DialogTitle>
            <DialogDescription>Devis d&apos;exemple</DialogDescription>
          </div>
          {preview.url && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={preview.url} alt={alt} className="h-auto w-full border border-line" />
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
