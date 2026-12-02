/**
 * Écran de choix de l'établissement — affiché après connexion lorsque
 * l'utilisateur a accès à plusieurs établissements.
 *
 * Le jeton reçu à la connexion ne porte aucun établissement
 * (`requires_agency_selection = true`) : tant que le choix n'est pas fait,
 * l'API refuse toute route métier (`403 agency_required`). La sélection
 * renvoie une nouvelle paire de jetons, puis redirige vers le tableau de bord.
 */
"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Building2, Loader2, MapPin, ShieldCheck, Star } from "lucide-react";

import {
  useAgencies,
  useCurrentUser,
  useSelectAgency,
} from "@/hooks/useAuth";
import { shouldLeaveAgencySelection } from "@/lib/agency-selection";
import { handleApiError } from "@/lib/api/client";

export default function SelectAgencyPage() {
  const router = useRouter();
  const { data: user } = useCurrentUser();
  const { data: agencies, isLoading, isError, error } = useAgencies();
  const selectAgency = useSelectAgency();

  // Accès direct alors qu'un établissement est déjà actif : rien à choisir.
  useEffect(() => {
    if (shouldLeaveAgencySelection(user)) {
      router.replace("/");
    }
  }, [user, router]);

  const userName =
    [user?.first_name, user?.last_name].filter(Boolean).join(" ") ||
    user?.email ||
    "Utilisateur";

  const errorMessage = selectAgency.error
    ? handleApiError(selectAgency.error).message
    : isError
      ? handleApiError(error).message
      : null;

  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas px-4 py-10">
      <div className="w-full max-w-3xl">
        <header className="mb-8 text-center">
          <div className="mb-4 flex justify-center">
            <span className="flex h-14 w-14 items-center justify-center rounded-full bg-primary-soft">
              <Building2 className="h-7 w-7 text-primary" />
            </span>
          </div>
          <h1 className="text-page font-semibold text-ink">
            Sélectionnez votre établissement
          </h1>
          <p className="mt-2 text-body text-muted">
            Bonjour {userName}. Choisissez l&apos;établissement sur lequel vous
            souhaitez travailler.
          </p>
        </header>

        {errorMessage && (
          <div className="mb-4 rounded-control bg-danger-soft p-3 text-body text-danger">
            {errorMessage}
          </div>
        )}

        {isLoading ? (
          <div className="flex items-center justify-center gap-2 py-16 text-muted">
            <Loader2 className="h-5 w-5 animate-spin" />
            Chargement des établissements…
          </div>
        ) : agencies && agencies.length > 0 ? (
          <ul className="grid gap-3 sm:grid-cols-2">
            {agencies.map((agency) => {
              const isPending =
                selectAgency.isPending && selectAgency.variables === agency.id;
              return (
                <li key={agency.id}>
                  <button
                    type="button"
                    onClick={() => selectAgency.mutate(agency.id)}
                    disabled={selectAgency.isPending}
                    className="flex h-full w-full items-start gap-3 rounded-control border border-line bg-surface p-4 text-left transition-colors hover:border-primary hover:bg-subtle disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    <span className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-control bg-primary-soft">
                      {isPending ? (
                        <Loader2 className="h-5 w-5 animate-spin text-primary" />
                      ) : (
                        <Building2 className="h-5 w-5 text-primary" />
                      )}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-body font-semibold text-ink">
                        {agency.name}
                      </span>
                      {(agency.is_headquarters || agency.can_admin) && (
                        <span className="mt-1 flex flex-wrap items-center gap-2">
                          {agency.is_headquarters && (
                            <span className="inline-flex items-center gap-1 rounded-full bg-warning-soft px-2 py-0.5 text-tiny font-medium text-warning">
                              <Star className="h-3 w-3" />
                              Siège
                            </span>
                          )}
                          {agency.can_admin && (
                            <span className="inline-flex items-center gap-1 rounded-full bg-primary-soft px-2 py-0.5 text-tiny font-medium text-primary">
                              <ShieldCheck className="h-3 w-3" />
                              Administration
                            </span>
                          )}
                        </span>
                      )}
                      <span className="mt-1 flex flex-wrap items-center gap-3 text-small text-muted">
                        {agency.code && <span>Code {agency.code}</span>}
                        {agency.city && (
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="h-3 w-3" />
                            {agency.city}
                          </span>
                        )}
                      </span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        ) : (
          <div className="rounded-control border border-line bg-surface p-8 text-center text-body text-muted">
            Aucun établissement actif n&apos;est associé à votre compte.
            Contactez votre administrateur.
          </div>
        )}
      </div>
    </div>
  );
}
