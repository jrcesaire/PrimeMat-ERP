/**
 * Écran de choix de l'établissement — affiché après connexion lorsque
 * l'utilisateur a accès à plusieurs établissements.
 *
 * Le jeton reçu à la connexion ne porte aucun établissement
 * (`requires_agency_selection = true`) : tant que le choix n'est pas fait,
 * l'API refuse toute route métier (`403 agency_required`). La sélection
 * renvoie une nouvelle paire de jetons, puis redirige vers le tableau de bord.
 *
 * Les profils habilités (`agency:view` / superadministrateur) disposent en plus
 * d'un accès aux **paramètres du groupe** : le panneau « Établissements »
 * s'ouvre ici, sans passer par le tableau de bord — utile pour créer le site
 * que l'on s'apprête à rejoindre. Les routes `/core/agencies` et `/core/users`
 * sont ouvertes à un jeton « en attente de choix » (cf. `dependencies/auth.py`).
 */
"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Building2,
  Loader2,
  MapPin,
  Settings,
  ShieldCheck,
  Star,
  X,
} from "lucide-react";

import { EstablishmentsTab } from "@/components/settings/establishments-tab";
import {
  useAgencies,
  useCurrentUser,
  useSelectAgency,
} from "@/hooks/useAuth";
import {
  canOpenGroupSettings,
  isAgencySwitch,
  shouldLeaveAgencySelection,
} from "@/lib/agency-selection";
import { handleApiError } from "@/lib/api/client";

export default function SelectAgencyPage() {
  const router = useRouter();
  const { data: user } = useCurrentUser();
  const { data: agencies, isLoading, isError, error } = useAgencies();
  const selectAgency = useSelectAgency();
  // Paramètres du groupe : panneau modal, sans quitter le choix du site.
  const [showSettings, setShowSettings] = useState(false);

  // Changement volontaire de site (menu du compte) : l'écran reste ouvert.
  const [switching, setSwitching] = useState(false);

  // Accès direct alors qu'un établissement est déjà actif : rien à choisir.
  useEffect(() => {
    const wantsSwitch = isAgencySwitch(window.location.search);
    setSwitching(wantsSwitch);
    if (shouldLeaveAgencySelection(user, wantsSwitch)) {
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

  const canManageSettings = canOpenGroupSettings(user);
  const canAssignUsers =
    user?.is_superuser === true ||
    (user?.permissions ?? []).includes("user:edit");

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
          {switching && user?.agency && (
            <button
              type="button"
              onClick={() => router.back()}
              className="mt-3 text-body font-medium text-primary hover:underline"
            >
              Rester sur {user.agency.name}
            </button>
          )}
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

        {/* Administration du groupe : accessible sans avoir choisi un site,
            pour créer ou corriger un établissement avant d'y entrer. */}
        {canManageSettings && (
          <div className="mt-8 flex flex-col items-center gap-2">
            <button
              type="button"
              onClick={() => setShowSettings(true)}
              className="inline-flex items-center gap-2 rounded-control border border-line bg-surface px-4 py-2 text-body text-muted transition-colors hover:border-primary hover:text-ink"
            >
              <Settings className="h-4 w-4" />
              Paramètres du groupe
            </button>
            <p className="text-small text-faint">
              Gérer les établissements et les comptes, sans choisir de site.
            </p>
          </div>
        )}
      </div>

      {showSettings && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Paramètres des établissements"
          className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/60 p-4 sm:p-8"
          onClick={() => setShowSettings(false)}
        >
          <div
            className="w-full max-w-5xl rounded-card bg-canvas p-6 shadow-xl"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="mb-5 flex items-start justify-between gap-4">
              <div>
                <h2 className="text-title font-semibold text-ink">
                  Paramètres du groupe
                </h2>
                <p className="text-body text-muted">
                  Création, identité et affectation des comptes du groupe.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowSettings(false)}
                aria-label="Fermer les paramètres"
                className="rounded p-1.5 text-faint transition-colors hover:bg-subtle hover:text-muted"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <EstablishmentsTab
              isSuperuser={user?.is_superuser === true}
              canAssign={canAssignUsers}
            />
          </div>
        </div>
      )}
    </div>
  );
}
