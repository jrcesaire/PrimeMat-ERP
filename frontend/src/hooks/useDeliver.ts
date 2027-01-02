/**
 * Avancement d'un bon de livraison, avec le contrôle du paiement.
 *
 * Le serveur refuse de livrer une vente non soldée. Sous le plafond, un
 * responsable (`order:credit_override`) peut donner son accord ; les autres, et
 * tout le monde au-delà du plafond, reçoivent le motif du refus.
 */
"use client";

import { AxiosError } from "axios";
import { useConfirm } from "@/components/ui/confirm";
import { usePermission } from "@/hooks/useAuth";
import { useUpdateDeliveryStatus } from "@/hooks/useOperations";
import { handleApiError } from "@/lib/api/client";

export function useDeliver() {
  const updateStatus = useUpdateDeliveryStatus();
  const confirm = useConfirm();
  const can = usePermission();

  const advance = async (deliveryId: number, status: string): Promise<void> => {
    try {
      await updateStatus.mutateAsync({ deliveryId, status });
    } catch (error: unknown) {
      const code =
        error instanceof AxiosError
          ? (error.response?.data as { code?: string } | undefined)?.code
          : undefined;
      const message = handleApiError(error).message;
      if (code !== "credit_limit" && code !== "credit_blocked") {
        alert(message);
        return;
      }
      const allowed = code === "credit_limit" && can("order:credit_override");
      const { confirmed } = await confirm({
        title: allowed ? "Livrer sans paiement complet ?" : "Vente non soldée",
        description: message,
        confirmLabel: allowed ? "Autoriser la livraison" : "Compris",
        hideCancelButton: !allowed,
        tone: "warning",
        autoFocusConfirm: !allowed,
      });
      if (!confirmed || !allowed) return;
      await updateStatus
        .mutateAsync({ deliveryId, status, creditOverride: true })
        .catch((failure: unknown) => alert(handleApiError(failure).message));
    }
  };

  return { advance, isPending: updateStatus.isPending };
}
