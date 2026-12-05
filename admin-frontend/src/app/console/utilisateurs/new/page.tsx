/**
 * Console — création d'un compte.
 *
 * Le mot de passe **n'est pas saisi** : le serveur en génère un et le renvoie une
 * seule fois (Q-14), le changement étant imposé à la première connexion. C'est ce
 * qui évite qu'un administrateur connaisse durablement les identifiants de ses
 * utilisateurs.
 */
"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, UserPlus } from "lucide-react";

import { PageHeader } from "@/components/console/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { AgencyPicker } from "@/components/users/agency-picker";
import { GeneratedPasswordDialog } from "@/components/users/generated-password";
import { RolePicker } from "@/components/users/role-picker";
import { useCurrentUser } from "@/hooks/useAuth";
import { useAgenciesList, useCreateUser, useRolesList } from "@/hooks/useUsersAdmin";
import { handleApiError } from "@/lib/api/client";
import type { UserAdminCreated } from "@/lib/types";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

interface FormErrors {
  first_name?: string;
  last_name?: string;
  email?: string;
}

export default function NewUserPage() {
  const router = useRouter();
  const { data: currentUser } = useCurrentUser();
  const roles = useRolesList();
  const agencies = useAgenciesList();
  const create = useCreateUser();

  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [roleIds, setRoleIds] = useState<number[]>([]);
  const [agencyIds, setAgencyIds] = useState<number[]>([]);
  const [defaultAgencyId, setDefaultAgencyId] = useState<number | null>(null);

  const [errors, setErrors] = useState<FormErrors>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [created, setCreated] = useState<UserAdminCreated | null>(null);

  const validate = (): boolean => {
    const next: FormErrors = {};
    if (!firstName.trim()) next.first_name = "Le prénom est obligatoire.";
    if (!lastName.trim()) next.last_name = "Le nom est obligatoire.";
    if (!EMAIL_PATTERN.test(email.trim())) next.email = "Adresse e-mail invalide.";
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setServerError(null);
    if (!validate()) return;
    if (!currentUser?.company_id) {
      setServerError("Entreprise introuvable : rechargez la page.");
      return;
    }

    create.mutate(
      {
        email: email.trim().toLowerCase(),
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        phone: phone.trim() || null,
        company_id: currentUser.company_id,
        role_ids: roleIds,
        agency_ids: agencyIds,
        agency_id: defaultAgencyId,
      },
      {
        onSuccess: (data) => setCreated(data),
        onError: (err) => setServerError(handleApiError(err).message),
      },
    );
  };

  return (
    <>
      <PageHeader
        title="Nouveau compte"
        description="Le mot de passe provisoire est généré par le serveur et affiché une seule fois."
        actions={
          <Link
            href="/console/utilisateurs"
            className="inline-flex h-10 items-center gap-2 rounded-control border border-line bg-surface px-3 text-body text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Retour à la liste
          </Link>
        }
      />

      <form onSubmit={submit} noValidate className="flex max-w-[720px] flex-col gap-4">
        <Card>
          <CardHeader>
            <CardTitle>Identité</CardTitle>
          </CardHeader>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="first_name">Prénom</Label>
              <Input
                id="first_name"
                name="first_name"
                autoComplete="off"
                required
                value={firstName}
                onChange={(event) => setFirstName(event.target.value)}
                invalid={Boolean(errors.first_name)}
              />
              {errors.first_name && (
                <p className="text-small text-danger">{errors.first_name}</p>
              )}
            </div>

            <div className="flex flex-col gap-1.5">
              <Label htmlFor="last_name">Nom</Label>
              <Input
                id="last_name"
                name="last_name"
                autoComplete="off"
                required
                value={lastName}
                onChange={(event) => setLastName(event.target.value)}
                invalid={Boolean(errors.last_name)}
              />
              {errors.last_name && (
                <p className="text-small text-danger">{errors.last_name}</p>
              )}
            </div>

            <div className="flex flex-col gap-1.5">
              <Label htmlFor="email">Adresse e-mail</Label>
              <Input
                id="email"
                name="email"
                type="email"
                inputMode="email"
                autoComplete="off"
                spellCheck={false}
                required
                placeholder="nom@entreprise.ci"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                invalid={Boolean(errors.email)}
              />
              {errors.email && (
                <p className="text-small text-danger">{errors.email}</p>
              )}
            </div>

            <div className="flex flex-col gap-1.5">
              <Label htmlFor="phone">Téléphone (facultatif)</Label>
              <Input
                id="phone"
                name="phone"
                type="tel"
                inputMode="tel"
                autoComplete="off"
                placeholder="+225 07 00 00 00 00"
                value={phone}
                onChange={(event) => setPhone(event.target.value)}
              />
            </div>
          </div>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Rôles</CardTitle>
            <span className="text-small text-faint">
              {roleIds.length === 0
                ? "Aucun sélectionné"
                : `${roleIds.length} sélectionné(s)`}
            </span>
          </CardHeader>
          {roles.isLoading ? (
            <p className="text-body text-muted">Chargement des rôles…</p>
          ) : (
            <RolePicker
              roles={roles.data ?? []}
              selected={roleIds}
              onChange={setRoleIds}
            />
          )}
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Établissements</CardTitle>
            <span className="text-small text-faint">
              Défaut :{" "}
              {(agencies.data ?? []).find((agency) => agency.id === defaultAgencyId)
                ?.name ?? "aucun"}
            </span>
          </CardHeader>
          {agencies.isLoading ? (
            <p className="text-body text-muted">Chargement des établissements…</p>
          ) : (
            <AgencyPicker
              agencies={agencies.data ?? []}
              selected={agencyIds}
              defaultAgencyId={defaultAgencyId}
              onChange={(ids, defaultId) => {
                setAgencyIds(ids);
                setDefaultAgencyId(defaultId);
              }}
            />
          )}
        </Card>

        <div aria-live="polite" className="min-h-[20px]">
          {serverError && <p className="text-body text-danger">{serverError}</p>}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" loading={create.isPending}>
            {!create.isPending && <UserPlus className="h-4 w-4" aria-hidden="true" />}
            Créer le compte
          </Button>
          <Link
            href="/console/utilisateurs"
            className="inline-flex h-10 items-center rounded-control px-3 text-body text-muted hover:bg-subtle hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
          >
            Annuler
          </Link>
        </div>
      </form>

      <GeneratedPasswordDialog
        open={created !== null}
        onClose={() => {
          const id = created?.id;
          setCreated(null);
          router.push(id ? `/console/utilisateurs/${id}` : "/console/utilisateurs");
        }}
        email={created?.email ?? ""}
        password={created?.generated_password}
      />
    </>
  );
}

