/**
 * Cadre des écrans dans l'affichage « Brume ».
 *
 * Menu des modules permanent, en-tête flottant qui chevauche le panneau, et
 * contenu de la page dans ce panneau unique. Les pages elles-mêmes sont les
 * mêmes que dans l'affichage classique : seul leur cadre change.
 */
"use client";

import { useState } from "react";
import { ArrowLeft, Bell, Search, X } from "lucide-react";

import { ThemeToggle } from "@/components/dashboard/ThemeToggle";
import { AccountMenuContent } from "@/components/layout/account-menu";
import { BrumeRail } from "@/components/layout/brume-rail";
import { GlobalSearch } from "@/components/layout/global-search";
import { RelayIndicator } from "@/components/relay/relay-indicator";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import {
  useCurrentAgency,
  useCurrentCompany,
  useCurrentUser,
} from "@/hooks/useAuth";
import { useAppLocation } from "@/hooks/useAppLocation";
import { useBackNavigation } from "@/hooks/useBackNavigation";
import { useGuardedPush } from "@/lib/leave-guard";

/** Classes du cadre, partagées avec `app/dashboard/layout.tsx`. */
export const BRUME_FRAME =
  "brume-backdrop flex h-screen flex-col gap-2 p-2 md:flex-row md:gap-4 md:p-4";
export const BRUME_COLUMN = "flex min-h-0 min-w-0 flex-1 flex-col";
export const BRUME_PANEL =
  "app-main min-h-0 flex-1 overflow-y-auto focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary rounded-card border border-edge bg-canvas px-4 pb-6 pt-14 md:px-6";

/** En-tête flottant : il chevauche le haut du panneau (`-mb-8`). */
export function BrumeHeader() {
  const goTo = useGuardedPush();
  const goBack = useBackNavigation();
  const location = useAppLocation();
  const { data: user } = useCurrentUser();
  const { data: company } = useCurrentCompany();
  const { agency } = useCurrentAgency();
  const [searching, setSearching] = useState(false);

  const companyName = company?.name ?? "GEA ERP";
  const userName =
    user?.full_name ||
    [user?.first_name, user?.last_name].filter(Boolean).join(" ") ||
    user?.email ||
    "Utilisateur";

  return (
    <header className="brume-header relative z-20 mx-2 -mb-8 flex min-h-[72px] shrink-0 items-center gap-2 rounded-card border border-edge bg-header px-4 md:mx-6">
      <div className="flex min-w-0 items-center gap-2 md:flex-1">
        <Button
          variant="ghost"
          size="icon"
          className="shrink-0"
          onClick={goBack}
          title="Retour à l'écran précédent"
          aria-label="Retour à l'écran précédent"
        >
          <ArrowLeft className="h-4 w-4" />
        </Button>
        <button
          type="button"
          onClick={() => goTo("/")}
          title="Toutes les applications"
          className="hidden min-w-0 items-center gap-2 text-left lg:flex"
        >
          {company?.logo ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={company.logo}
              alt=""
              className="h-10 w-10 shrink-0 rounded-control object-contain"
            />
          ) : (
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-control bg-primary text-body font-bold text-white">
              {companyName.slice(0, 3).toUpperCase()}
            </span>
          )}
          <span className="min-w-0">
            <span className="block truncate text-body font-semibold text-ink">
              {companyName}
            </span>
            <span className="block truncate text-small text-muted">
              {agency?.name ?? company?.establishment ?? "Espace entreprise"}
            </span>
          </span>
        </button>
      </div>

      {/* Intitulé d'écran : le `h1` reste celui de la page. */}
      {searching ? (
        <GlobalSearch className="w-full max-w-[320px]" />
      ) : (
        <p className="min-w-0 truncate text-heading font-medium tracking-tight text-ink lg:text-[32px] lg:leading-10">
          {location.page}
        </p>
      )}

      <div className="flex min-w-0 flex-1 items-center justify-end gap-2">
        <RelayIndicator />
        <Button
          variant="ghost"
          size="icon"
          className="hidden sm:inline-flex"
          onClick={() => setSearching((open) => !open)}
          aria-expanded={searching}
          aria-label={searching ? "Fermer la recherche" : "Rechercher"}
          title={searching ? "Fermer la recherche" : "Rechercher"}
        >
          {searching ? <X className="h-4 w-4" /> : <Search className="h-4 w-4" />}
        </Button>
        <span className="hidden sm:inline-flex">
          <ThemeToggle />
        </span>
        <Button
          variant="ghost"
          size="icon"
          aria-label="Notifications"
          title="Notifications"
        >
          <Bell className="h-4 w-4" />
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger
            aria-label={`Compte de ${userName}`}
            title={userName}
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-control bg-rail text-body font-semibold text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
          >
            {userName.slice(0, 1).toUpperCase()}
          </DropdownMenuTrigger>
          <AccountMenuContent />
        </DropdownMenu>
      </div>
    </header>
  );
}

/** Cadre complet, pour les écrans hors `/dashboard` (lanceur d'applications). */
export function BrumeShell({ children }: { children: React.ReactNode }) {
  return (
    <div className={BRUME_FRAME}>
      <BrumeRail orientation="vertical" />
      <div className={BRUME_COLUMN}>
        <BrumeHeader />
        <main className={BRUME_PANEL}>{children}</main>
      </div>
      <BrumeRail orientation="horizontal" />
    </div>
  );
}
