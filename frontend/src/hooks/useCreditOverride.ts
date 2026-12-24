/**
 * Dérogation au plafond de crédit.
 *
 * Le serveur bloque une vente qui dépasse le plafond du client. Un responsable
 * (`order:credit_override`) se voit proposer de passer outre ; les autres
 * reçoivent le message de refus.
 */
"use client";

import { AxiosError } from "axios";
import { useConfirm } from "@/components/ui/confirm";
import { usePermission } from "@/hooks/useAuth";
import { handleApiError } from "@/lib/api/client";

/** L'utilisateur a renoncé : aucun message d'erreur à afficher. */
export class CreditOverrideDeclined extends Error {}

export function useCreditOverride() {
  const confirm = useConfirm();
  const can = usePermission();

  return async function withCreditOverride<T>(
    action: (creditOverride: boolean) => Promise<T>,
  ): Promise<T> {
    try {
      return await action(false);
    } catch (error: unknown) {
      const code =
        error instanceof AxiosError
          ? (error.response?.data as { code?: string } | undefined)?.code
          : undefined;
      if (code !== "credit_limit" || !can("order:credit_override")) throw error;

      const { confirmed } = await confirm({
        title: "Dépasser le plafond de crédit ?",
        description: handleApiError(error).message,
        confirmLabel: "Autoriser le dépassement",
        cancelLabel: "Annuler",
        tone: "warning",
        autoFocusConfirm: false,
      });
      if (!confirmed) throw new CreditOverrideDeclined();
      return action(true);
    }
  };
}
