/**
 * Paramètres › Établissements.
 *
 * Permet à un administrateur habilité de créer un établissement (succursale),
 * d'en modifier l'identité, d'y affecter des utilisateurs et — pour le
 * superadministrateur — de déléguer le droit « administre tous les
 * établissements ».
 */
"use client";

import { FormDialog } from "@/components/ui/form-dialog";
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Check, Loader2, Pencil, Plus, Star, Users, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { apiClient, handleApiError } from "@/lib/api/client";
import {
  agencyPayload,
  agencyToDraft,
  assignmentDiff,
  EMPTY_AGENCY_DRAFT,
  toggleId,
  validateAgencyDraft,
  type AgencyDraft,
  type AgencyDraftErrors,
} from "@/lib/agency-admin";
import type { Agency, AgencyMember, User } from "@/lib/types";

const AGENCIES_KEY = ["settings", "agencies"];
const COMPANY_USERS_KEY = ["settings", "company-users"];

/** Réponse paginée de `/core/users`. */
interface UserPage {
  items: User[];
  total: number;
}

function errorMessage(error: unknown): string {
  const message = handleApiError(error).message;
  return typeof message === "string" ? message : "Opération refusée";
}

export function EstablishmentsTab({
  isSuperuser,
  canAssign,
}: {
  isSuperuser: boolean;
  /** L'utilisateur peut affecter des comptes (`user:edit`). */
  canAssign: boolean;
}) {
  const queryClient = useQueryClient();

  const [mode, setMode] = useState<
    { type: "idle" } | { type: "create" } | { type: "edit"; id: number }
  >({ type: "idle" });
  const [draft, setDraft] = useState<AgencyDraft>(EMPTY_AGENCY_DRAFT);
  const [errors, setErrors] = useState<AgencyDraftErrors>({});
  const [usersAgencyId, setUsersAgencyId] = useState<number | null>(null);
  const [pendingUserIds, setPendingUserIds] = useState<number[]>([]);
  const [feedback, setFeedback] = useState<
    { tone: "success" | "danger"; text: string } | null
  >(null);

  const agenciesQuery = useQuery({
    queryKey: AGENCIES_KEY,
    queryFn: async (): Promise<Agency[]> => {
      const response = await apiClient.get("/core/agencies/");
      return response.data;
    },
  });

  const companyUsersQuery = useQuery({
    queryKey: COMPANY_USERS_KEY,
    queryFn: async (): Promise<User[]> => {
      const response = await apiClient.get("/core/users/", {
        params: { limit: 200 },
      });
      return (response.data as UserPage).items ?? [];
    },
    // La liste des comptes n'est utile qu'au panneau d'affectation.
    enabled: canAssign && usersAgencyId !== null,
  });

  const agencyUsersQuery = useQuery({
    queryKey: ["settings", "agency-users", usersAgencyId],
    queryFn: async (): Promise<AgencyMember[]> => {
      const response = await apiClient.get(
        `/core/agencies/${usersAgencyId}/users`,
      );
      return response.data;
    },
    enabled: canAssign && usersAgencyId !== null,
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: AGENCIES_KEY });
    queryClient.invalidateQueries({ queryKey: ["settings", "agency-users"] });
    queryClient.invalidateQueries({ queryKey: ["agencies"] });
    queryClient.invalidateQueries({ queryKey: ["user"] });
  };

  const createAgency = useMutation({
    mutationFn: async (payload: Record<string, unknown>) =>
      (await apiClient.post("/core/agencies/", payload)).data as Agency,
    onSuccess: (agency) => {
      invalidate();
      setMode({ type: "idle" });
      setFeedback({
        tone: "success",
        text: `Établissement « ${agency.name} » créé.`,
      });
    },
    onError: (error) => setFeedback({ tone: "danger", text: errorMessage(error) }),
  });

  const updateAgency = useMutation({
    mutationFn: async ({
      id,
      payload,
    }: {
      id: number;
      payload: Record<string, unknown>;
    }) => (await apiClient.put(`/core/agencies/${id}`, payload)).data as Agency,
    onSuccess: (agency) => {
      invalidate();
      setMode({ type: "idle" });
      setFeedback({
        tone: "success",
        text: `Établissement « ${agency.name} » mis à jour.`,
      });
    },
    onError: (error) => setFeedback({ tone: "danger", text: errorMessage(error) }),
  });

  const assignUsers = useMutation({
    mutationFn: async ({
      agencyId,
      userIds,
    }: {
      agencyId: number;
      userIds: number[];
    }) => {
      if (userIds.length === 0) return [] as User[];
      const response = await apiClient.post(
        `/core/agencies/${agencyId}/users`,
        { user_ids: userIds },
      );
      return response.data as User[];
    },
    onSuccess: () => {
      invalidate();
      setFeedback({ tone: "success", text: "Affectations enregistrées." });
    },
    onError: (error) => setFeedback({ tone: "danger", text: errorMessage(error) }),
  });

  const removeUser = useMutation({
    mutationFn: async ({
      agencyId,
      userId,
    }: {
      agencyId: number;
      userId: number;
    }) => {
      await apiClient.delete(`/core/agencies/${agencyId}/users/${userId}`);
    },
    onSuccess: () => invalidate(),
    onError: (error) => setFeedback({ tone: "danger", text: errorMessage(error) }),
  });

  const setGroupRole = useMutation({
    mutationFn: async ({
      agencyId,
      userId,
      groupAdmin,
      groupAuditor,
    }: {
      agencyId: number;
      userId: number;
      groupAdmin?: boolean;
      groupAuditor?: boolean;
    }) => {
      await apiClient.put(`/core/agencies/${agencyId}/roles`, {
        user_id: userId,
        group_admin: groupAdmin,
        group_auditor: groupAuditor,
      });
    },
    onSuccess: () => {
      invalidate();
      queryClient.invalidateQueries({ queryKey: COMPANY_USERS_KEY });
      setFeedback({
        tone: "success",
        text: "Rôle de portée groupe mis à jour.",
      });
    },
    onError: (error) => setFeedback({ tone: "danger", text: errorMessage(error) }),
  });

  const agencies = agenciesQuery.data ?? [];
  const companyUsers = companyUsersQuery.data ?? [];
  const busy =
    createAgency.isPending || updateAgency.isPending || assignUsers.isPending;

  /** Ouvre le formulaire en création. */
  const startCreate = () => {
    setMode({ type: "create" });
    setDraft({ ...EMPTY_AGENCY_DRAFT });
    setErrors({});
    setFeedback(null);
    setUsersAgencyId(null);
  };

  /** Ouvre le formulaire en modification. */
  const startEdit = (agency: Agency) => {
    setMode({ type: "edit", id: agency.id });
    setDraft(agencyToDraft(agency));
    setErrors({});
    setFeedback(null);
    setUsersAgencyId(null);
  };

  /**
   * Ouvre le panneau d'affectation. Les cases sont synchronisées avec la
   * réponse du serveur (effet ci-dessous), jamais avec un état local vide —
   * sinon « Enregistrer » retirerait toutes les affectations existantes.
   */
  const startUsers = (agency: Agency) => {
    setMode({ type: "idle" });
    setUsersAgencyId(agency.id);
    setPendingUserIds([]);
  };

  useEffect(() => {
    if (usersAgencyId !== null && agencyUsersQuery.data) {
      setPendingUserIds(agencyUsersQuery.data.map((user) => user.id));
    }
  }, [usersAgencyId, agencyUsersQuery.data]);

  const submit = () => {
    const validation = validateAgencyDraft(draft);
    setErrors(validation);
    if (Object.keys(validation).length > 0) return;
    const payload = agencyPayload(draft);
    if (mode.type === "create") createAgency.mutate(payload);
    else if (mode.type === "edit") {
      updateAgency.mutate({ id: mode.id, payload });
    }
  };

  /** Applique les ajouts et retraits calculés sur les cases cochées. */
  const saveAssignments = () => {
    if (usersAgencyId === null) return;
    const current = (agencyUsersQuery.data ?? []).map((user) => user.id);
    const { toAdd, toRemove } = assignmentDiff(current, pendingUserIds);
    if (toAdd.length > 0) {
      assignUsers.mutate({ agencyId: usersAgencyId, userIds: toAdd });
    }
    for (const userId of toRemove) {
      removeUser.mutate({ agencyId: usersAgencyId, userId });
    }
    if (toAdd.length === 0 && toRemove.length === 0) {
      setFeedback({
        tone: "success",
        text: "Aucune modification à enregistrer.",
      });
    }
  };

  const editing =
    mode.type === "edit" ? agencies.find((a) => a.id === mode.id) ?? null : null;
  const usersAgency =
    usersAgencyId !== null
      ? agencies.find((a) => a.id === usersAgencyId) ?? null
      : null;
  // Rôles de portée groupe par utilisateur (source : réponse serveur).
  const memberFlags = new Map(
    (agencyUsersQuery.data ?? []).map((member) => [member.id, member]),
  );

  return (
    <div className="space-y-6">
      {feedback && mode.type === "idle" && (
        <div
          className={
            feedback.tone === "success"
              ? "rounded-control bg-success-soft p-3 text-body text-success"
              : "rounded-control bg-danger-soft p-3 text-body text-danger"
          }
        >
          {feedback.text}
        </div>
      )}

      {/* ---------------- Création / modification ---------------- */}
      <FormDialog
        open={mode.type !== "idle"}
        onOpenChange={(open) => !open && setMode({ type: "idle" })}
        title={
          mode.type === "edit"
            ? `Modifier « ${editing?.name ?? ""} »`
            : "Nouvel établissement"
        }
        error={feedback?.tone === "danger" ? feedback.text : null}
        pending={busy}
        onSubmit={submit}
      >
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="settings-establishments-tab-1" className="mb-1 block text-small font-medium text-ink">
                Nom *
              </label>
              <Input id="settings-establishments-tab-1"
                value={draft.name}
                invalid={Boolean(errors.name)}
                placeholder="Yopougon"
                onChange={(event) =>
                  setDraft({ ...draft, name: event.target.value })
                }
              />
              {errors.name && (
                <p className="mt-1 text-small text-danger">{errors.name}</p>
              )}
            </div>
            <div>
              <label htmlFor="settings-establishments-tab-2" className="mb-1 block text-small font-medium text-ink">
                Code
              </label>
              <Input id="settings-establishments-tab-2"
                value={draft.code}
                invalid={Boolean(errors.code)}
                placeholder="AG-02"
                onChange={(event) =>
                  setDraft({ ...draft, code: event.target.value })
                }
              />
              {errors.code && (
                <p className="mt-1 text-small text-danger">{errors.code}</p>
              )}
            </div>
            <div>
              <label htmlFor="settings-establishments-tab-3" className="mb-1 block text-small font-medium text-ink">
                Code numérotation *
              </label>
              <Input id="settings-establishments-tab-3"
                value={draft.short_code}
                invalid={Boolean(errors.short_code)}
                placeholder="YOP"
                maxLength={3}
                className="uppercase"
                onChange={(event) =>
                  setDraft({ ...draft, short_code: event.target.value })
                }
              />
              {errors.short_code ? (
                <p className="mt-1 text-small text-danger">{errors.short_code}</p>
              ) : (
                <p className="mt-1 text-small text-muted">
                  3 caractères, préfixe des numéros de documents du site.
                </p>
              )}
            </div>
            <div>
              <label htmlFor="settings-establishments-tab-street" className="mb-1 block text-small font-medium text-ink">
                Adresse
              </label>
              <Input id="settings-establishments-tab-street"
                value={draft.street}
                placeholder="Rue, quartier, repère"
                onChange={(event) =>
                  setDraft({ ...draft, street: event.target.value })
                }
              />
            </div>
            <div>
              <label htmlFor="settings-establishments-tab-4" className="mb-1 block text-small font-medium text-ink">
                Ville
              </label>
              <Input id="settings-establishments-tab-4"
                value={draft.city}
                placeholder="Abidjan"
                onChange={(event) =>
                  setDraft({ ...draft, city: event.target.value })
                }
              />
            </div>
            <div>
              <label htmlFor="settings-establishments-tab-5" className="mb-1 block text-small font-medium text-ink">
                Téléphone
              </label>
              <Input id="settings-establishments-tab-5"
                value={draft.phone}
                placeholder="+225 01 02 03 04"
                onChange={(event) =>
                  setDraft({ ...draft, phone: event.target.value })
                }
              />
            </div>
            <div>
              <label htmlFor="settings-establishments-tab-6" className="mb-1 block text-small font-medium text-ink">
                E-mail
              </label>
              <Input id="settings-establishments-tab-6"
                type="email"
                value={draft.email}
                invalid={Boolean(errors.email)}
                placeholder="yopougon@entreprise.ci"
                onChange={(event) =>
                  setDraft({ ...draft, email: event.target.value })
                }
              />
              {errors.email && (
                <p className="mt-1 text-small text-danger">{errors.email}</p>
              )}
            </div>
            <div className="flex items-end gap-3">
              <Switch
                checked={draft.is_active}
                onCheckedChange={(value) =>
                  setDraft({ ...draft, is_active: value })
                }
                label="Établissement actif"
              />
              <span className="text-body text-ink">
                {draft.is_active ? "Actif" : "Désactivé"}
              </span>
            </div>
          </div>
      </FormDialog>

      {/* ---------------- Affectation des utilisateurs ---------------- */}
      {usersAgency && canAssign && (
        <Card className="p-6">
          <div className="mb-4 flex items-start justify-between gap-3">
            <h2 className="flex items-center gap-2 text-title font-semibold">
              <Users className="h-5 w-5 text-primary" />
              Utilisateurs — {usersAgency.name}
            </h2>
            <Button
              variant="ghost"
              size="icon"
              onClick={() => setUsersAgencyId(null)}
              aria-label="Fermer"
              title="Fermer"
            >
              <X className="h-4 w-4" />
            </Button>
          </div>

          {agencyUsersQuery.isLoading || companyUsersQuery.isLoading ? (
            <p className="flex items-center gap-2 py-6 text-muted">
              <Loader2 className="h-4 w-4 animate-spin" />
              Chargement des comptes…
            </p>
          ) : (
            <ul className="divide-y divide-line">
              {companyUsers.map((user) => {
                const checked = pendingUserIds.includes(user.id);
                const member = memberFlags.get(user.id);
                return (
                  <li
                    key={user.id}
                    className="flex flex-wrap items-center justify-between gap-3 py-2"
                  >
                    <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-2">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setPendingUserIds(toggleId(pendingUserIds, user.id))
                        }
                        className="h-4 w-4 cursor-pointer accent-[var(--btn-primary-bg)]"
                      />
                      <span className="min-w-0">
                        <span className="block truncate text-body text-ink">
                          {[user.first_name, user.last_name]
                            .filter(Boolean)
                            .join(" ") || user.email}
                        </span>
                        <span className="block truncate text-small text-muted">
                          {user.email}
                        </span>
                      </span>
                    </label>
                    {isSuperuser && member && (
                      <span className="flex flex-wrap items-center gap-4 text-small text-muted">
                        <label
                          className="flex items-center gap-2"
                          title="Administre tous les établissements de l'entreprise"
                        >
                          <Switch
                            checked={member.group_admin}
                            onCheckedChange={(value) =>
                              setGroupRole.mutate({
                                agencyId: usersAgency.id,
                                userId: user.id,
                                groupAdmin: value,
                              })
                            }
                            label="Administrateur groupe"
                          />
                          Admin groupe
                        </label>
                        <label
                          className="flex items-center gap-2"
                          title="Consultation de tous les établissements, sans écriture"
                        >
                          <Switch
                            checked={member.group_auditor}
                            onCheckedChange={(value) =>
                              setGroupRole.mutate({
                                agencyId: usersAgency.id,
                                userId: user.id,
                                groupAuditor: value,
                              })
                            }
                            label="Auditeur groupe"
                          />
                          Auditeur
                        </label>
                      </span>
                    )}
                  </li>
                );
              })}
              {companyUsers.length === 0 && (
                <li className="py-4 text-muted">Aucun compte à affecter.</li>
              )}
            </ul>
          )}

          <div className="mt-4 flex gap-2">
            <Button
              onClick={saveAssignments}
              disabled={assignUsers.isPending || removeUser.isPending}
            >
              {assignUsers.isPending || removeUser.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Check className="h-4 w-4" />
              )}
              Enregistrer les affectations
            </Button>
            <Button variant="outline" onClick={() => setUsersAgencyId(null)}>
              Fermer
            </Button>
          </div>
        </Card>
      )}

      {/* ---------------- Liste des établissements ---------------- */}
      <Card className="p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="flex items-center gap-2 text-title font-semibold">
            <Building2 className="h-5 w-5 text-primary" />
            Établissements
            <span className="text-body font-normal text-muted">
              ({agencies.length})
            </span>
          </h2>
          <Button onClick={startCreate}>
            <Plus className="h-4 w-4" />
            Nouvel établissement
          </Button>
        </div>

        {agenciesQuery.isLoading ? (
          <p className="flex items-center gap-2 py-6 text-muted">
            <Loader2 className="h-4 w-4 animate-spin" />
            Chargement…
          </p>
        ) : agenciesQuery.isError ? (
          <p className="py-4 text-danger">
            {errorMessage(agenciesQuery.error)}
          </p>
        ) : agencies.length === 0 ? (
          <p className="py-4 text-muted">
            Aucun établissement. Créez le premier pour isoler comptabilité,
            trésorerie et facturation par site.
          </p>
        ) : (
          <ul className="divide-y divide-line">
            {agencies.map((agency) => {
              const city = agencyToDraft(agency).city;
              return (
                <li
                  key={agency.id}
                  className="flex flex-wrap items-center justify-between gap-3 py-3"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="truncate text-body font-medium text-ink">
                        {agency.name}
                      </span>
                      {agency.is_headquarters && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-warning-soft px-2 py-0.5 text-tiny font-medium text-warning">
                          <Star className="h-3 w-3" />
                          Siège
                        </span>
                      )}
                      {agency.is_active === false && (
                        <span className="rounded-full bg-subtle px-2 py-0.5 text-tiny font-medium text-muted">
                          Désactivé
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 flex flex-wrap items-center gap-3 text-small text-muted">
                      {agency.code && <span>Code {agency.code}</span>}
                      {agency.short_code && (
                        <span>Numérotation {agency.short_code}</span>
                      )}
                      {city && <span>{city}</span>}
                      {agency.phone && <span>{agency.phone}</span>}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => startEdit(agency)}
                    >
                      <Pencil className="h-4 w-4" />
                      Modifier
                    </Button>
                    {canAssign && (
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => startUsers(agency)}
                      >
                        <Users className="h-4 w-4" />
                        Utilisateurs
                      </Button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Card>
    </div>
  );
}
