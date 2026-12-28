/**
 * FormDialog — fenêtre des formulaires d'ajout.
 *
 * Un seul comportement dans tout l'ERP : arrière-plan flouté, titre et boutons
 * toujours visibles, contenu défilant, Entrée pour valider. Un clic à côté ne
 * ferme pas la fenêtre : la saisie serait perdue sans avertissement.
 *
 * Le parcours de vente n'emploie pas de fenêtre : voir `form-screen`.
 */
"use client";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "@/components/ui/dialog";
import { Notice } from "@/components/ui/notice";
import { useFormSubmit } from "@/hooks/useFormSubmit";
import { cn } from "@/lib/utils";

const SIZES = {
  sm: "max-w-md",
  md: "max-w-2xl",
  lg: "max-w-4xl",
  /** Document complet : devis, fiche produit. */
  full: "h-[calc(100dvh-2rem)] max-w-[90rem]",
} as const;

export interface FormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: React.ReactNode;
  description?: React.ReactNode;
  size?: keyof typeof SIZES;
  /** Message d'erreur, affiché au-dessus des boutons. */
  error?: React.ReactNode;
  /** Enregistre ; absent, la fenêtre n'a pas de pied (contenu autonome). */
  onSubmit?: () => unknown;
  submitLabel?: string;
  /** Enregistrement en cours : bouton occupé, fermeture bloquée. */
  pending?: boolean;
  submitDisabled?: boolean;
  /** Faux quand Entrée sert déjà dans le formulaire (recherche, lignes). */
  submitOnEnter?: boolean;
  children: React.ReactNode;
}

export function FormDialog({
  open,
  onOpenChange,
  title,
  description,
  size = "md",
  error,
  onSubmit,
  submitLabel = "Enregistrer",
  pending = false,
  submitDisabled = false,
  submitOnEnter = true,
  children,
}: FormDialogProps) {
  const { bodyRef, submit, handleKeyDown } = useFormSubmit({
    onSubmit,
    pending,
    submitDisabled,
    submitOnEnter,
  });

  return (
    <Dialog open={open} onOpenChange={(next) => (next || !pending) && onOpenChange(next)}>
      <DialogContent
        className={cn("flex flex-col gap-0 overflow-hidden p-0", SIZES[size])}
        onInteractOutside={(event) => event.preventDefault()}
        {...(description ? {} : { "aria-describedby": undefined })}
      >
        <div className="shrink-0 space-y-1 border-b border-line py-4 pl-6 pr-14">
          <DialogTitle className="text-title">{title}</DialogTitle>
          {description && <DialogDescription>{description}</DialogDescription>}
        </div>

        <div
          ref={bodyRef}
          onKeyDown={handleKeyDown}
          className={cn(
            "min-h-0 flex-1 overflow-y-auto px-6 py-5",
            // Hauteur imposée : la colonne permet de coller un bloc en bas.
            size === "full" ? "flex flex-col gap-4 [&>*]:shrink-0" : "space-y-4",
          )}
        >
          {children}
        </div>

        {(onSubmit || error) && (
          <div className="shrink-0 space-y-3 border-t border-line px-6 py-4">
            {error && <Notice tone="danger">{error}</Notice>}
            {onSubmit && (
              <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
                <DialogClose asChild>
                  <Button type="button" variant="outline" disabled={pending}>
                    Annuler
                  </Button>
                </DialogClose>
                <Button
                  type="button"
                  loading={pending}
                  disabled={submitDisabled}
                  onClick={submit}
                >
                  {submitLabel}
                </Button>
              </div>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
