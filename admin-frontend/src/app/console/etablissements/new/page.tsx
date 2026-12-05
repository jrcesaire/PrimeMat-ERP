/**
 * Console — création d'un établissement.
 *
 * Le code court est obligatoire dès la création : il préfixe toute la
 * numérotation du site (D-03). Le corriger plus tard laisserait des numéros
 * hétérogènes, d'où le refus de créer sans lui.
 */
"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";

import { AgencyForm } from "@/components/agencies/agency-form";
import { PageHeader } from "@/components/console/page-header";
import { useCreateAgency } from "@/hooks/useAgenciesAdmin";
import { handleApiError } from "@/lib/api/client";

export default function NewAgencyPage() {
  const router = useRouter();
  const create = useCreateAgency();

  return (
    <>
      <PageHeader
        title="Nouvel établissement"
        description="Un site de plus dans l'entreprise : il apparaîtra à la sélection de connexion des comptes qui y sont affectés."
        actions={
          <Link
            href="/console/etablissements"
            className="inline-flex h-10 items-center gap-2 rounded-control border border-line bg-surface px-3 text-body text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Liste des établissements
          </Link>
        }
      />

      <AgencyForm
        submitLabel="Créer l'établissement"
        submitting={create.isPending}
        onSubmit={(payload) =>
          create.mutate(payload, {
            onSuccess: (agency) => router.push(`/console/etablissements/${agency.id}`),
          })
        }
        onCancel={
          <Link
            href="/console/etablissements"
            className="inline-flex h-10 items-center rounded-control px-3 text-body text-muted hover:bg-subtle hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
          >
            Annuler
          </Link>
        }
      />

      <div aria-live="polite" className="mt-2 min-h-[20px]">
        {create.isError && (
          <p className="text-body text-danger">
            {handleApiError(create.error).message}
          </p>
        )}
      </div>
    </>
  );
}
