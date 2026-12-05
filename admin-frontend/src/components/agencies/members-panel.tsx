/**
 * Membres d'un établissement : affectation, retrait, délégation groupe.
 *
 * Les rôles de portée groupe (`group_admin`, `group_auditor`) **élargissent le
 * périmètre** d'un compte : la délégation est réservée au superutilisateur et
 * n'est pas transitive. L'interface le reflète : les boutons n'apparaissent que
 * pour un superutilisateur, et le serveur le vérifie de toute façon.
 */
"use client";

import { useMemo, useState } from "react";
import { Crown, ShieldCheck, UserMinus, UserPlus } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorAlert } from "@/components/ui/error-alert";
import { Label } from "@/components/ui/label";
import { LoadingBlock } from "@/components/ui/skeleton";
import {
  useAgencyMembers,
  useAssignAgencyMembers,
  useAssignableUsers,
  useRemoveAgencyMember,
  useSetGroupRole,
} from "@/hooks/useAgenciesAdmin";
import { useCurrentUser } from "@/hooks/useAuth";
import { handleApiError } from "@/lib/api/client";
import { displayName, initials } from "@/lib/users";

export function MembersPanel({ agencyId }: { agencyId: number }) {
  const { data: current } = useCurrentUser();
  const members = useAgencyMembers(agencyId);
  const candidates = useAssignableUsers();
  const assign = useAssignAgencyMembers(agencyId);
  const remove = useRemoveAgencyMember(agencyId);
  const delegate = useSetGroupRole(agencyId);
  const [selected, setSelected] = useState("");

  const items = useMemo(() => members.data ?? [], [members.data]);
  const memberIds = useMemo(() => new Set(items.map((item) => item.id)), [items]);
  const available = useMemo(
    () =>
      (candidates.data ?? []).filter((candidate) => !memberIds.has(candidate.id)),
    [candidates.data, memberIds],
  );

  if (members.isError) {
    return (
      <ErrorAlert
        message={handleApiError(members.error).message}
        onRetry={() => void members.refetch()}
      />
    );
  }
  if (members.isLoading) {
    return <LoadingBlock label="Chargement des comptes affectés…" />;
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Comptes affectés ({items.length})</CardTitle>
      </CardHeader>

      {items.length === 0 ? (
        <p className="text-body text-muted">
          Aucun compte n&apos;est affecté à cet établissement.
        </p>
      ) : (
        <ul className="divide-y divide-line">
          {items.map((member) => (
            <li
              key={member.id}
              className="flex flex-wrap items-center justify-between gap-3 py-2.5"
            >
              <div className="flex min-w-0 items-center gap-2.5">
                <span
                  aria-hidden="true"
                  className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-neutral-soft text-tiny font-semibold text-muted"
                >
                  {initials(member.first_name, member.last_name)}
                </span>
                <span className="min-w-0">
                  <span className="block truncate text-body font-medium text-ink">
                    {displayName(member.first_name, member.last_name)}
                  </span>
                  <span className="block truncate text-small text-muted">
                    {member.email}
                  </span>
                </span>
              </div>

              <div className="flex flex-wrap items-center gap-1">
                {member.is_superuser && <Badge variant="default">Superadmin</Badge>}
                {member.group_admin && (
                  <Badge variant="info">
                    <Crown className="mr-1 h-3 w-3" aria-hidden="true" />
                    Administrateur groupe
                  </Badge>
                )}
                {member.group_auditor && (
                  <Badge variant="secondary">Auditeur groupe</Badge>
                )}
                {!member.group_admin &&
                  !member.group_auditor &&
                  !member.is_superuser && <Badge variant="outline">Site</Badge>}
                {!member.is_active && <Badge variant="warning">Désactivé</Badge>}
              </div>

              <div className="flex items-center gap-1">
                {current?.is_superuser && !member.is_superuser && (
                  <Button
                    variant="ghost"
                    size="sm"
                    title={
                      member.group_admin
                        ? "Retirer l'administration groupe"
                        : "Donner l'administration de tous les sites"
                    }
                    loading={
                      delegate.isPending && delegate.variables?.userId === member.id
                    }
                    onClick={() =>
                      delegate.mutate({
                        userId: member.id,
                        groupAdmin: !member.group_admin,
                      })
                    }
                  >
                    <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                    {member.group_admin ? "Retirer groupe" : "Promouvoir"}
                  </Button>
                )}
                <Button
                  variant="ghost"
                  size="sm"
                  title="Retirer de cet établissement"
                  disabled={member.id === current?.id}
                  loading={remove.isPending && remove.variables === member.id}
                  onClick={() => remove.mutate(member.id)}
                >
                  <UserMinus className="h-4 w-4" aria-hidden="true" />
                  Retirer
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}

      <div className="mt-4 flex flex-col gap-2 border-t border-line pt-4 sm:flex-row sm:items-end">
        <div className="flex flex-1 flex-col gap-1.5">
          <Label htmlFor="member-add">Affecter un compte</Label>
          <select
            id="member-add"
            className="h-10 rounded-control border border-line bg-surface px-3 text-body text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
            value={selected}
            onChange={(event) => setSelected(event.target.value)}
          >
            <option value="">Choisir un compte…</option>
            {available.map((candidate) => (
              <option key={candidate.id} value={candidate.id}>
                {displayName(candidate.first_name, candidate.last_name)} —{" "}
                {candidate.email}
              </option>
            ))}
          </select>
        </div>
        <Button
          variant="secondary"
          loading={assign.isPending}
          disabled={!selected}
          onClick={() => {
            assign.mutate([Number(selected)], { onSuccess: () => setSelected("") });
          }}
        >
          <UserPlus className="h-4 w-4" aria-hidden="true" />
          Affecter
        </Button>
      </div>

      <div aria-live="polite" className="mt-2 min-h-[20px]">
        {(assign.isError || remove.isError || delegate.isError) && (
          <p className="text-body text-danger">
            {handleApiError(assign.error ?? remove.error ?? delegate.error).message}
          </p>
        )}
      </div>
    </Card>
  );
}
