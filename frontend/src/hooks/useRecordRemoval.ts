/**
 * Suppression d'une fiche, avec l'archivage en repli.
 *
 * Le serveur refuse de supprimer une fiche qui a servi : on propose alors de
 * l'archiver, sans obliger à chercher une autre commande.
 */
"use client";

import { useConfirm } from "@/components/ui/confirm";
import { useCurrentUser } from "@/hooks/useAuth";
import { handleApiError } from "@/lib/api/client";
import { isRecordInUse } from "@/lib/archive";

interface Removal {
  name: string;
  /** Ce que la suppression emporte. */
  consequence: string;
  remove: () => Promise<unknown>;
  archive: () => Promise<unknown>;
}

export function useRecordRemoval() {
  const confirm = useConfirm();
  const { data: user } = useCurrentUser();
  const everywhere = user?.is_superuser === true;

  const attempt = async (title: string, action: () => Promise<unknown>) => {
    try {
      await action();
    } catch (error: unknown) {
      await confirm({
        title,
        description: handleApiError(error).message,
        confirmLabel: "Fermer",
        hideCancelButton: true,
        tone: "warning",
      });
    }
  };

  const archive = async (name: string, action: () => Promise<unknown>, reason?: string) => {
    const { confirmed } = await confirm({
      title: reason ? `Archiver « ${name} » à la place ?` : `Archiver « ${name} » ?`,
      description:
        (reason ? `${reason} ` : "") +
        "Une fiche archivée n'est plus proposée au choix" +
        (everywhere ? ", dans aucun établissement" : "") +
        ". Ses documents restent intacts et vous pourrez la rétablir.",
      confirmLabel: "Archiver",
      cancelLabel: "Annuler",
      tone: "warning",
    });
    if (confirmed) await attempt("Archivage impossible", action);
  };

  const remove = async ({ name, consequence, remove: action, archive: fallback }: Removal) => {
    const { confirmed } = await confirm({
      title: `Supprimer « ${name} » ?`,
      description:
        `${consequence} ` +
        (everywhere ? "La suppression vaut pour tous les établissements. " : "") +
        "Si la fiche a déjà servi, vous pourrez l'archiver.",
      confirmLabel: "Supprimer",
      cancelLabel: "Annuler",
      tone: "danger",
    });
    if (!confirmed) return;
    await attempt("Suppression impossible", async () => {
      try {
        await action();
      } catch (error: unknown) {
        if (!isRecordInUse(error)) throw error;
        await archive(name, fallback, handleApiError(error).message);
      }
    });
  };

  const restore = (action: () => Promise<unknown>) => attempt("Rétablissement impossible", action);

  return { remove, archive, restore };
}
