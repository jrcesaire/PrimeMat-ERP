/**
 * Choix de l'établissement à administrer.
 *
 * L'écran n'apparaît que si le jeton est « en attente de choix » (plusieurs
 * établissements). Un utilisateur mono-affectation ne le voit jamais.
 */
"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Building2, LogOut } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ErrorAlert } from "@/components/ui/error-alert";
import { LoadingBlock } from "@/components/ui/skeleton";
import {
  LOGIN_PATH,
  useAgencies,
  useLogout,
  useSelectAgency,
} from "@/hooks/useAuth";
import { isAuthenticated } from "@/lib/auth/auth";
import { handleApiError } from "@/lib/api/client";

export default function SelectAgencyPage() {
  const router = useRouter();
  const logout = useLogout();
  const { data: agencies, isLoading, isError, error, refetch } = useAgencies();
  const selectAgency = useSelectAgency();

  useEffect(() => {
    if (!isAuthenticated()) router.replace(LOGIN_PATH);
  }, [router]);

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-heading font-semibold text-ink">
          Établissement à administrer
        </h1>
        <p className="mt-1 text-body text-muted">
          Les droits s&apos;appliquent au site choisi. Vous pourrez en changer
          depuis l&apos;en-tête.
        </p>
      </div>

      {isError && (
        <ErrorAlert
          message={handleApiError(error).message}
          onRetry={() => void refetch()}
        />
      )}

      {isLoading && <LoadingBlock label="Chargement des établissements…" />}

      {!isLoading && agencies && agencies.length === 0 && (
        <Card>
          <p className="text-body text-ink">Aucun établissement actif.</p>
          <p className="mt-1 text-body text-muted">
            Demandez à un administrateur de vous affecter à un site.
          </p>
        </Card>
      )}

      <ul className="flex flex-col gap-2">
        {agencies?.map((agency) => (
          <li key={agency.id}>
            <button
              type="button"
              className="flex w-full items-start justify-between gap-3 rounded-card border border-line bg-surface p-4 text-left transition-colors hover:border-primary hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
              onClick={() => selectAgency.mutate(agency.id)}
              disabled={selectAgency.isPending}
            >
              <span className="flex min-w-0 items-start gap-3">
                <Building2
                  className="mt-0.5 h-4 w-4 shrink-0 text-primary"
                  aria-hidden="true"
                />
                <span className="min-w-0">
                  <span className="block truncate text-body font-medium text-ink">
                    {agency.name}
                  </span>
                  <span className="mt-0.5 block text-small text-muted">
                    {[agency.code, agency.city].filter(Boolean).join(" · ") || "—"}
                  </span>
                </span>
              </span>
              {agency.is_headquarters && <Badge variant="secondary">Siège</Badge>}
            </button>
          </li>
        ))}
      </ul>

      <div className="mt-2 flex justify-center">
        <Button
          variant="ghost"
          size="sm"
          onClick={() => logout.mutate()}
          loading={logout.isPending}
        >
          {!logout.isPending && <LogOut className="h-4 w-4" aria-hidden="true" />}
          Se déconnecter
        </Button>
      </div>
    </div>
  );
}
