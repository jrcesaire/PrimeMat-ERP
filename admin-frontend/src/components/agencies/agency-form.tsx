/**
 * Formulaire d'établissement — création et modification.
 *
 * Le **code court** (3 caractères) est validé côté client avec la même règle que
 * le serveur : il préfixe toute la numérotation du site (D-03) et ne se change
 * pas sans conséquence, d'où le rappel affiché sous le champ.
 */
"use client";

import { useState } from "react";
import { Building2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { normalizeShortCode, shortCodeError } from "@/lib/agencies";
import type { AgencyAdmin, AgencyAdminPayload } from "@/lib/types";

export interface AgencyFormValues {
  name: string;
  shortCode: string;
  code: string;
  phone: string;
  email: string;
  slogan: string;
  ncc: string;
  rccm: string;
  shareCapital: string;
  isActive: boolean;
}

function initialValues(agency?: AgencyAdmin | null): AgencyFormValues {
  return {
    name: agency?.name ?? "",
    shortCode: agency?.short_code ?? "",
    code: agency?.code ?? "",
    phone: agency?.phone ?? "",
    email: agency?.email ?? "",
    slogan: agency?.slogan ?? "",
    ncc: agency?.ncc ?? "",
    rccm: agency?.rccm ?? "",
    shareCapital: agency?.share_capital ?? "",
    isActive: agency?.is_active ?? true,
  };
}

export function AgencyForm({
  agency,
  submitLabel,
  submitting,
  onSubmit,
  onCancel,
}: {
  agency?: AgencyAdmin | null;
  submitLabel: string;
  submitting: boolean;
  onSubmit: (payload: AgencyAdminPayload) => void;
  onCancel: React.ReactNode;
}) {
  const [values, setValues] = useState<AgencyFormValues>(() => initialValues(agency));
  const [error, setError] = useState<string | null>(null);

  const set = <K extends keyof AgencyFormValues>(
    key: K,
    value: AgencyFormValues[K],
  ) => setValues((current) => ({ ...current, [key]: value }));

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!values.name.trim()) {
      setError("Le nom de l'établissement est obligatoire.");
      return;
    }
    const codeError = shortCodeError(values.shortCode);
    if (codeError) {
      setError(codeError);
      return;
    }
    setError(null);

    onSubmit({
      name: values.name.trim(),
      short_code: normalizeShortCode(values.shortCode),
      code: values.code.trim() || null,
      phone: values.phone.trim() || null,
      email: values.email.trim() || null,
      slogan: values.slogan.trim() || null,
      ncc: values.ncc.trim() || null,
      rccm: values.rccm.trim() || null,
      share_capital: values.shareCapital.trim() || null,
      is_active: values.isActive,
    });
  };

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <Card className="max-w-[760px]">
        <CardHeader>
          <CardTitle>Identité de l&apos;établissement</CardTitle>
        </CardHeader>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="agency-name">Nom</Label>
            <Input
              id="agency-name"
              name="name"
              autoComplete="off"
              required
              placeholder="Yopougon"
              value={values.name}
              onChange={(event) => set("name", event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="agency-short-code">Code établissement</Label>
            <Input
              id="agency-short-code"
              name="short_code"
              autoComplete="off"
              spellCheck={false}
              required
              maxLength={3}
              placeholder="YOP"
              className="uppercase"
              value={values.shortCode}
              onChange={(event) => set("shortCode", event.target.value)}
              aria-describedby="agency-short-code-help"
            />
            <p id="agency-short-code-help" className="text-small text-faint">
              3 lettres ou chiffres. Préfixe les numéros de pièces du site
              (factures, bons de livraison…).
            </p>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="agency-code">Code interne (facultatif)</Label>
            <Input
              id="agency-code"
              name="code"
              autoComplete="off"
              spellCheck={false}
              placeholder="YOP-01"
              value={values.code}
              onChange={(event) => set("code", event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="agency-phone">Téléphone</Label>
            <Input
              id="agency-phone"
              name="phone"
              type="tel"
              autoComplete="off"
              placeholder="+225 27 00 00 00 00"
              value={values.phone}
              onChange={(event) => set("phone", event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="agency-email">E-mail du site</Label>
            <Input
              id="agency-email"
              name="email"
              type="email"
              autoComplete="off"
              placeholder="yopougon@entreprise.ci"
              value={values.email}
              onChange={(event) => set("email", event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="agency-slogan">Enseigne (facultatif)</Label>
            <Input
              id="agency-slogan"
              name="slogan"
              autoComplete="off"
              placeholder="PrimeMat Yopougon"
              value={values.slogan}
              onChange={(event) => set("slogan", event.target.value)}
            />
          </div>
        </div>
      </Card>

      <Card className="max-w-[760px]">
        <CardHeader>
          <CardTitle>Mentions légales du site</CardTitle>
        </CardHeader>
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="agency-ncc">NCC</Label>
            <Input
              id="agency-ncc"
              name="ncc"
              autoComplete="off"
              value={values.ncc}
              onChange={(event) => set("ncc", event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="agency-rccm">RCCM</Label>
            <Input
              id="agency-rccm"
              name="rccm"
              autoComplete="off"
              value={values.rccm}
              onChange={(event) => set("rccm", event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="agency-capital">Capital social</Label>
            <Input
              id="agency-capital"
              name="share_capital"
              autoComplete="off"
              inputMode="decimal"
              value={values.shareCapital}
              onChange={(event) => set("shareCapital", event.target.value)}
            />
          </div>
        </div>
        <label className="mt-4 flex items-center gap-2 text-body text-ink">
          <input
            type="checkbox"
            name="is_active"
            className="h-4 w-4 rounded border-line"
            checked={values.isActive}
            onChange={(event) => set("isActive", event.target.checked)}
          />
          Établissement ouvert (décoché = fermé, sans être archivé)
        </label>
      </Card>

      <div aria-live="polite" className="min-h-[20px]">
        {error && <p className="text-body text-danger">{error}</p>}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" loading={submitting}>
          {!submitting && <Building2 className="h-4 w-4" aria-hidden="true" />}
          {submitLabel}
        </Button>
        {onCancel}
      </div>
    </form>
  );
}

