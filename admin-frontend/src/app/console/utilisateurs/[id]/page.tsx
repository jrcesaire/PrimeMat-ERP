/**
 * Console — fiche d'un compte.
 *
 * Trois onglets, un seul écran : **Rôles**, **Établissements**, **Accès**. L'onglet
 * est porté par l'URL (`?onglet=acces`) : un lien peut donc désigner directement
 * l'écran de révocation.
 *
 * Chaque onglet enregistre **séparément** : on n'engage pas une modification des
 * rôles en validant un changement d'établissement.
 */
"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";

import { PageHeader } from "@/components/console/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorAlert } from "@/components/ui/error-alert";
import { LoadingBlock } from "@/components/ui/skeleton";
import { AccountStatusBadges } from "@/components/users/account-status";
import { AccessPanel } from "@/components/users/access-panel";
import { AgencyPicker } from "@/components/users/agency-picker";
import { IdentityForm } from "@/components/users/identity-form";
import { RolePicker } from "@/components/users/role-picker";
import {
  useAgenciesList,
  useRolesList,
  useSetUserAgencies,
  useSetUserRoles,
  useUserAdmin,
} from "@/hooks/useUsersAdmin";
import { handleApiError } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format";
import { displayName, initials } from "@/lib/users";
import { cn } from "@/lib/utils";

const TABS = [
  { key: "identite", label: "Identité" },
  { key: "roles", label: "Rôles" },
  { key: "etablissements", label: "Établissements" },
  { key: "acces", label: "Accès" },
] as const;

type TabKey = (typeof TABS)[number]["key"];

function UserDetailScreen() {
  const params = useParams<{ id: string }>();
  const searchParams = useSearchParams();
  const router = useRouter();
  const userId = Number(params?.id);
  const numericId = Number.isFinite(userId) ? userId : null;

  const rawTab = searchParams.get("onglet");
  const tab: TabKey = (TABS.find((item) => item.key === rawTab)?.key ??
    "identite") as TabKey;

  const { data: user, isLoading, isError, error, refetch } = useUserAdmin(numericId);
  const roles = useRolesList();
  const agencies = useAgenciesList();

  const setRoles = useSetUserRoles(numericId ?? 0);
  const setAgencies = useSetUserAgencies(numericId ?? 0);

  const [selectedRoles, setSelectedRoles] = useState<number[]>([]);
  const [selectedAgencies, setSelectedAgencies] = useState<number[]>([]);
  const [defaultAgency, setDefaultAgency] = useState<number | null>(null);
  const [feedback, setFeedback] = useState<{ tone: "ok" | "ko"; message: string } | null>(
    null,
  );

  // La fiche fait foi : à chaque (re)chargement, les sélections suivent le serveur.
  useEffect(() => {
    if (!user) return;
    setSelectedRoles(user.roles.map((role) => role.id));
    setSelectedAgencies(user.agency_ids);
    setDefaultAgency(user.agency_id ?? user.agency_ids[0] ?? null);
  }, [user]);

  if (isLoading) {
    return (
      <>
        <PageHeader title="Compte" />
        <LoadingBlock label="Chargement du compte…" />
      </>
    );
  }

  if (isError || !user) {
    return (
      <>
        <PageHeader title="Compte" />
        <ErrorAlert
          message={handleApiError(error).message}
          onRetry={() => void refetch()}
        />
      </>
    );
  }

  const rolesDirty =
    [...selectedRoles].sort().join(",") !==
    user.roles
      .map((role) => role.id)
      .sort()
      .join(",");
  const currentDefault = user.agency_id ?? user.agency_ids[0] ?? null;
  const agenciesDirty =
    [...selectedAgencies].sort().join(",") !== [...user.agency_ids].sort().join(",") ||
    defaultAgency !== currentDefault;

  return (
    <>
      <PageHeader
        title={displayName(user.first_name, user.last_name)}
        description={user.email}
        meta={`Créé le ${formatDateTime(user.created_at)}`}
        actions={
          <Link
            href="/console/utilisateurs"
            className="inline-flex h-10 items-center gap-2 rounded-control border border-line bg-surface px-3 text-body text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Liste
          </Link>
        }
      />

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <span
          aria-hidden="true"
          className="flex h-10 w-10 items-center justify-center rounded-full bg-neutral-soft text-small font-semibold text-muted"
        >
          {initials(user.first_name, user.last_name)}
        </span>
        <AccountStatusBadges user={user} />
        <span className="text-small text-muted">
          {user.agency_name ?? "Aucun établissement principal"}
        </span>
      </div>

      <nav aria-label="Sections de la fiche" className="mb-4 flex gap-1 border-b border-line">
        {TABS.map((item) => {
          const active = item.key === tab;
          return (
            <Link
              key={item.key}
              href={`/console/utilisateurs/${user.id}?onglet=${item.key}`}
              aria-current={active ? "page" : undefined}
              className={cn(
                "-mb-px border-b-2 px-3 py-2 text-body transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]",
                active
                  ? "border-primary font-medium text-primary"
                  : "border-transparent text-muted hover:text-ink",
              )}
            >
              {item.label}
            </Link>
          );
        })}
      </nav>

      <div aria-live="polite" className="mb-3 min-h-[20px]">
        {feedback && (
          <p
            className={
              feedback.tone === "ok"
                ? "text-body text-success"
                : "text-body text-danger"
            }
          >
            {feedback.message}
          </p>
        )}
      </div>

      {tab === "identite" && <IdentityForm user={user} />}

      {tab === "roles" && (
        <Card className="max-w-[720px]">
          <CardHeader>
            <CardTitle>Rôles attribués</CardTitle>
            <span className="text-small text-faint">
              {selectedRoles.length} sélectionné(s)
            </span>
          </CardHeader>
          <RolePicker
            roles={roles.data ?? []}
            selected={selectedRoles}
            onChange={setSelectedRoles}
            disabled={setRoles.isPending}
          />
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <Button
              onClick={() => {
                setFeedback(null);
                setRoles.mutate(selectedRoles, {
                  onSuccess: () =>
                    setFeedback({ tone: "ok", message: "Rôles enregistrés." }),
                  onError: (err) =>
                    setFeedback({ tone: "ko", message: handleApiError(err).message }),
                });
              }}
              disabled={!rolesDirty}
              loading={setRoles.isPending}
            >
              Enregistrer les rôles
            </Button>
            {rolesDirty && (
              <span className="text-small text-warning">
                Modifications non enregistrées
              </span>
            )}
          </div>
        </Card>
      )}

      {tab === "etablissements" && (
        <Card className="max-w-[720px]">
          <CardHeader>
            <CardTitle>Établissements</CardTitle>
            <span className="text-small text-faint">
              {selectedAgencies.length} affecté(s)
            </span>
          </CardHeader>
          <AgencyPicker
            agencies={agencies.data ?? []}
            selected={selectedAgencies}
            defaultAgencyId={defaultAgency}
            onChange={(ids, defaultId) => {
              setSelectedAgencies(ids);
              setDefaultAgency(defaultId);
            }}
            disabled={setAgencies.isPending}
          />
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <Button
              onClick={() => {
                setFeedback(null);
                setAgencies.mutate(
                  { agency_ids: selectedAgencies, default_agency_id: defaultAgency },
                  {
                    onSuccess: () =>
                      setFeedback({
                        tone: "ok",
                        message: "Affectations enregistrées.",
                      }),
                    onError: (err) =>
                      setFeedback({
                        tone: "ko",
                        message: handleApiError(err).message,
                      }),
                  },
                );
              }}
              disabled={!agenciesDirty}
              loading={setAgencies.isPending}
            >
              Enregistrer les affectations
            </Button>
            {agenciesDirty && (
              <span className="text-small text-warning">
                Modifications non enregistrées
              </span>
            )}
          </div>
        </Card>
      )}

      {tab === "acces" && (
        <div className="max-w-[720px]">
          <AccessPanel
            user={user}
            onDeleted={() => router.push("/console/utilisateurs")}
          />
        </div>
      )}
    </>
  );
}

export default function UserDetailPage() {
  return (
    <Suspense fallback={<LoadingBlock label="Chargement…" />}>
      <UserDetailScreen />
    </Suspense>
  );
}


