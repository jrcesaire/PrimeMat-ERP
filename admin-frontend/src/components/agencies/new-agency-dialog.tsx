/**
 * Console — création d'un établissement.
 *
 * Le code court est obligatoire dès la création : il préfixe toute la
 * numérotation du site (D-03). Le corriger plus tard laisserait des numéros
 * hétérogènes, d'où le refus de créer sans lui.
 */
"use client";

import { useRouter } from "next/navigation";

import { AgencyForm } from "@/components/agencies/agency-form";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/modal";
import { useCreateAgency } from "@/hooks/useAgenciesAdmin";
import { handleApiError } from "@/lib/api/client";

export function NewAgencyDialog({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const create = useCreateAgency();

  return (
    <Modal
      open
      onClose={onClose}
      title="Nouvel établissement"
      description="Un site de plus dans l'entreprise : il apparaîtra à la sélection de connexion des comptes qui y sont affectés."
      size="lg"
      dismissOnOverlay={false}
    >
      <AgencyForm
        submitLabel="Créer l'établissement"
        submitting={create.isPending}
        onSubmit={(payload) =>
          create.mutate(payload, {
            onSuccess: (agency) => router.push(`/console/etablissements/${agency.id}`),
          })
        }
        onCancel={
          <Button type="button" variant="ghost" onClick={onClose}>
            Annuler
          </Button>
        }
      />

      <div aria-live="polite" className="mt-2 min-h-[20px]">
        {create.isError && (
          <p className="text-body text-danger">
            {handleApiError(create.error).message}
          </p>
        )}
      </div>
    </Modal>
  );
}
