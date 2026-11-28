/**
 * Expédition d'un devis — fenêtre modale de choix.
 *
 * Remplace la saisie directe du montant dans la barre des totaux par un
 * bouton : un clic ouvre ce dialogue, qui propose les deux états attendus.
 *
 * - « Incluse » : port offert, aucun frais ajouté au total et le document
 *   imprime « Expédition : Incluse » ;
 * - « Non incluse » : un champ numérique apparaît pour saisir le montant,
 *   ajouté au total après la remise globale (hors TVA).
 *
 * Le parent reste seul détenteur de l'état : le dialogue travaille sur un
 * brouillon, réinitialisé à chaque ouverture, et ne remonte le choix qu'à la
 * confirmation.
 */
"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { NumberInput } from "@/components/ui/number-input";
import { formatCurrency } from "@/lib/utils";

interface Props {
  open: boolean;
  onClose: () => void;
  /** État courant du devis : expédition incluse (port offert). */
  included: boolean;
  /** Montant courant, ignoré quand l'expédition est incluse. */
  amount: number;
  onConfirm: (included: boolean, amount: number) => void;
}

export function ShippingDialog({ open, onClose, included, amount, onConfirm }: Props) {
  const [draftIncluded, setDraftIncluded] = useState(included);
  const [draftAmount, setDraftAmount] = useState(amount);

  // Chaque ouverture repart de l'état du devis : rien n'est retenu d'une
  // ouverture à l'autre.
  useEffect(() => {
    if (!open) return;
    setDraftIncluded(included);
    setDraftAmount(amount);
  }, [open, included, amount]);

  const roundedAmount = Math.max(0, Math.round(Number(draftAmount) || 0));

  return (
    <Dialog open={open} onOpenChange={(value) => !value && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Expédition</DialogTitle>
          <DialogDescription>
            Indiquez si les frais d&apos;expédition sont inclus dans le devis.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div className="flex flex-col gap-2">
            <label className="flex cursor-pointer items-start gap-2 rounded-control border border-line px-3 py-2 text-body">
              <input
                type="radio"
                name="shipping-included"
                className="mt-1 h-3.5 w-3.5 accent-primary"
                checked={draftIncluded}
                onChange={() => setDraftIncluded(true)}
              />
              <span>
                <span className="font-medium text-ink">Incluse</span>
                <span className="block text-small text-muted">
                  Port offert : aucun frais n&apos;est ajouté au total.
                </span>
              </span>
            </label>
            <label className="flex cursor-pointer items-start gap-2 rounded-control border border-line px-3 py-2 text-body">
              <input
                type="radio"
                name="shipping-included"
                className="mt-1 h-3.5 w-3.5 accent-primary"
                checked={!draftIncluded}
                onChange={() => setDraftIncluded(false)}
              />
              <span>
                <span className="font-medium text-ink">Non incluse</span>
                <span className="block text-small text-muted">
                  Les frais saisis sont ajoutés au total du devis.
                </span>
              </span>
            </label>
          </div>

          {!draftIncluded && (
            <div>
              <label
                htmlFor="shipping-amount"
                className="mb-1 block text-small font-medium text-muted"
              >
                Montant de l&apos;expédition
              </label>
              <NumberInput
                id="shipping-amount"
                min={0}
                autoFocus
                className="h-10 w-full text-right tabular-nums"
                value={draftAmount}
                onChange={(value) => setDraftAmount(value || 0)}
              />
              <p className="mt-1 text-small text-faint">
                Ajouté après la remise globale et hors assiette de TVA.
              </p>
            </div>
          )}
        </div>

        <DialogFooter className="flex-wrap items-center justify-between gap-2 sm:justify-between">
          <div className="flex items-center gap-3">
            <Button
              type="button"
              onClick={() => onConfirm(draftIncluded, roundedAmount)}
            >
              Confirmer
            </Button>
            <Button type="button" variant="outline" onClick={onClose}>
              Annuler
            </Button>
          </div>
          <span className="text-body text-muted">
            Expédition :{" "}
            <strong className="text-ink">
              {draftIncluded ? "Incluse" : formatCurrency(roundedAmount)}
            </strong>
          </span>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
