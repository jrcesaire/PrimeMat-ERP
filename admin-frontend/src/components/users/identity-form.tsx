/**
 * Formulaire d'identité d'un compte.
 *
 * Cinq champs, un seul enregistrement. L'e-mail est validé côté navigateur
 * **et** côté serveur (unicité) : la validation locale évite un aller-retour
 * inutile, elle ne remplace pas la contrainte de la base.
 */
"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useUpdateUserIdentity } from "@/hooks/useUsersAdmin";
import { handleApiError } from "@/lib/api/client";
import type { UserAdminDetail } from "@/lib/types";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function IdentityForm({ user }: { user: UserAdminDetail }) {
  const update = useUpdateUserIdentity(user.id);

  const [firstName, setFirstName] = useState(user.first_name);
  const [lastName, setLastName] = useState(user.last_name);
  const [email, setEmail] = useState(user.email);
  const [phone, setPhone] = useState(user.phone ?? "");
  const [shortCode, setShortCode] = useState(user.short_code ?? "");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  // La fiche fait foi : après un enregistrement (ou un rechargement), les champs
  // reprennent l'état du serveur.
  useEffect(() => {
    setFirstName(user.first_name);
    setLastName(user.last_name);
    setEmail(user.email);
    setPhone(user.phone ?? "");
    setShortCode(user.short_code ?? "");
  }, [user]);

  const dirty =
    firstName !== user.first_name ||
    lastName !== user.last_name ||
    email !== user.email ||
    phone !== (user.phone ?? "") ||
    shortCode !== (user.short_code ?? "");

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setSaved(false);

    if (!firstName.trim() || !lastName.trim()) {
      setError("Le prénom et le nom sont obligatoires.");
      return;
    }
    if (!EMAIL_PATTERN.test(email.trim())) {
      setError("Adresse e-mail invalide.");
      return;
    }
    if (!/^[A-Z][A-Z0-9]$/.test(shortCode)) {
      setError("Le code compte une lettre, puis une lettre ou un chiffre.");
      return;
    }

    update.mutate(
      {
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        email: email.trim().toLowerCase(),
        phone: phone.trim() || null,
        short_code: shortCode,
      },
      {
        onSuccess: () => setSaved(true),
        onError: (err) => setError(handleApiError(err).message),
      },
    );
  };

  return (
    <Card className="max-w-[720px]">
      <CardHeader>
        <CardTitle>Identité</CardTitle>
        {saved && <span className="text-small text-success">Enregistré</span>}
      </CardHeader>

      <form onSubmit={submit} noValidate className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="identity-first-name">Prénom</Label>
          <Input
            id="identity-first-name"
            name="first_name"
            autoComplete="off"
            required
            value={firstName}
            onChange={(event) => setFirstName(event.target.value)}
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="identity-last-name">Nom</Label>
          <Input
            id="identity-last-name"
            name="last_name"
            autoComplete="off"
            required
            value={lastName}
            onChange={(event) => setLastName(event.target.value)}
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="identity-email">Adresse e-mail</Label>
          <Input
            id="identity-email"
            name="email"
            type="email"
            inputMode="email"
            autoComplete="off"
            spellCheck={false}
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            invalid={Boolean(error)}
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="identity-phone">Téléphone</Label>
          <Input
            id="identity-phone"
            name="phone"
            type="tel"
            inputMode="tel"
            autoComplete="off"
            placeholder="+225 07 00 00 00 00"
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="identity-short-code">Code utilisateur</Label>
          <Input
            id="identity-short-code"
            name="short_code"
            autoComplete="off"
            spellCheck={false}
            maxLength={2}
            aria-describedby="identity-short-code-hint"
            value={shortCode}
            onChange={(event) => setShortCode(event.target.value.toUpperCase())}
          />
          <p id="identity-short-code-hint" className="text-small text-muted">
            Porté par les devis faits sans internet. Un code remplacé n&apos;est jamais
            redonné à quelqu&apos;un d&apos;autre.
          </p>
        </div>

        <div aria-live="polite" className="sm:col-span-2">
          {error && <p className="text-body text-danger">{error}</p>}
        </div>

        <div className="flex items-center gap-2 sm:col-span-2">
          <Button type="submit" disabled={!dirty} loading={update.isPending}>
            Enregistrer l&apos;identité
          </Button>
          {dirty && (
            <span className="text-small text-warning">
              Modifications non enregistrées
            </span>
          )}
        </div>
      </form>
    </Card>
  );
}
