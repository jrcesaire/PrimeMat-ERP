/**
 * Compte de trésorerie — fenêtre de création / modification.
 *
 * Un seul formulaire pour les deux usages :
 * - `account` absent ou `null` → création (`POST /finance/treasury/accounts`) ;
 * - `account` fourni → modification (`PUT /finance/treasury/accounts/{id}`),
 *   avec l'interrupteur « Compte actif » qui permet de désactiver un compte
 *   sans le supprimer : ses relevés et rapprochements sont conservés.
 *
 * Le formulaire travaille sur un brouillon réinitialisé à chaque ouverture :
 * fermer sans enregistrer ne laisse aucune trace. Le parent reste propriétaire
 * du message de confirmation (`onSaved`).
 */
"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import {
  useCreateTreasuryAccount,
  useUpdateTreasuryAccount,
} from "@/hooks/useTreasury";
import {
  buildTreasuryAccountPayload,
  EMPTY_TREASURY_ACCOUNT_FORM,
  treasuryFormFromAccount,
  type TreasuryAccountFormState,
} from "@/lib/treasury-account";
import type { TreasuryAccount } from "@/lib/types";

/** Message d'erreur renvoyé par l'API (`detail` FastAPI), sinon repli. */
function errMsg(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: string } } })
    ?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

interface Props {
  open: boolean;
  onClose: () => void;
  /** Compte à modifier ; `null` ou absent = création. */
  account?: TreasuryAccount | null;
  /** Appelé après un enregistrement réussi (`created` vrai à la création). */
  onSaved?: (account: TreasuryAccount, created: boolean) => void;
}

export function TreasuryAccountDialog({
  open,
  onClose,
  account = null,
  onSaved,
}: Props) {
  const createAccount = useCreateTreasuryAccount();
  const updateAccount = useUpdateTreasuryAccount();
  const [form, setForm] = useState<TreasuryAccountFormState>(
    EMPTY_TREASURY_ACCOUNT_FORM,
  );
  const [error, setError] = useState<string | null>(null);
  const pending = createAccount.isPending || updateAccount.isPending;
  const editing = account !== null;

  // Chaque ouverture repart de l'état réel du compte (ou d'un formulaire vide).
  useEffect(() => {
    if (!open) return;
    setForm(treasuryFormFromAccount(account));
    setError(null);
  }, [open, account]);

  const setField = <K extends keyof TreasuryAccountFormState>(
    key: K,
    value: TreasuryAccountFormState[K],
  ) => setForm((prev) => ({ ...prev, [key]: value }));

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);

    const payload = buildTreasuryAccountPayload(form);
    if (!payload.code || !payload.name || !payload.account_code) {
      setError(
        "Le code interne, le libellé et le compte comptable sont obligatoires.",
      );
      return;
    }

    try {
      if (account) {
        const saved = await updateAccount.mutateAsync({
          id: account.id,
          data: { ...payload, is_active: form.is_active },
        });
        onSaved?.(saved, false);
      } else {
        const saved = await createAccount.mutateAsync(payload);
        onSaved?.(saved, true);
      }
      onClose();
    } catch (err: unknown) {
      setError(
        errMsg(
          err,
          account
            ? "Impossible de modifier ce compte de trésorerie."
            : "Impossible de créer le compte de trésorerie.",
        ),
      );
    }
  };

  return (
    <Dialog open={open} onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>
            {account
              ? `Modifier le compte ${account.code}`
              : "Nouveau compte de trésorerie"}
          </DialogTitle>
          <DialogDescription>
            {editing
              ? "Le compte comptable rattaché détermine les écritures rapprochées avec les relevés."
              : "Banque, caisse ou mobile money — rattaché à un compte du plan comptable OHADA."}
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              label="Code interne"
              required
              hint="Court et unique : BQ1, CAI1, OM1…"
            >
              {({ id, describedBy, invalid }) => (
                <Input
                  id={id}
                  aria-describedby={describedBy}
                  invalid={invalid}
                  value={form.code}
                  onChange={(e) => setField("code", e.target.value)}
                  maxLength={20}
                  placeholder="ex. BQ1"
                  required
                />
              )}
            </Field>
            <Field label="Libellé" required>
              {({ id, invalid }) => (
                <Input
                  id={id}
                  invalid={invalid}
                  value={form.name}
                  onChange={(e) => setField("name", e.target.value)}
                  maxLength={120}
                  placeholder="ex. Compte bancaire SGCI"
                  required
                />
              )}
            </Field>
            <Field
              label="Compte comptable"
              required
              hint={
                editing
                  ? "Le modifier change le compte dont les écritures sont rapprochées."
                  : "Banque : 521. Caisse : 571. Complété par des zéros selon vos paramètres comptables."
              }
            >
              {({ id, describedBy, invalid }) => (
                <Input
                  id={id}
                  aria-describedby={describedBy}
                  invalid={invalid}
                  value={form.account_code}
                  onChange={(e) => setField("account_code", e.target.value)}
                  maxLength={10}
                  placeholder="521"
                  required
                />
              )}
            </Field>
            <Field label="Devise" hint="Code ISO sur 3 lettres (XOF, EUR…).">
              {({ id, describedBy, invalid }) => (
                <Input
                  id={id}
                  aria-describedby={describedBy}
                  invalid={invalid}
                  value={form.currency}
                  onChange={(e) => setField("currency", e.target.value)}
                  maxLength={3}
                  placeholder="XOF"
                  className="uppercase"
                />
              )}
            </Field>
            <Field label="Banque">
              {({ id, invalid }) => (
                <Input
                  id={id}
                  invalid={invalid}
                  value={form.bank_name}
                  onChange={(e) => setField("bank_name", e.target.value)}
                  maxLength={120}
                  placeholder="ex. SGCI"
                />
              )}
            </Field>
            <Field label="Numéro de compte">
              {({ id, invalid }) => (
                <Input
                  id={id}
                  invalid={invalid}
                  value={form.account_number}
                  onChange={(e) => setField("account_number", e.target.value)}
                  maxLength={64}
                  placeholder="ex. CI93 0001 2345 6789"
                />
              )}
            </Field>
          </div>

          {editing && (
            <div className="flex items-start justify-between gap-4 rounded-control border border-line px-3 py-2.5">
              <div>
                <p className="text-body font-medium text-ink">Compte actif</p>
                <p className="text-small text-muted">
                  Un compte désactivé garde ses relevés et rapprochements, mais
                  n&apos;est plus proposé pour de nouvelles opérations.
                </p>
              </div>
              <Switch
                checked={form.is_active}
                onCheckedChange={(checked) => setField("is_active", checked)}
                label="Compte actif"
              />
            </div>
          )}

          {error && (
            <p
              role="alert"
              className="rounded-control border border-danger/35 bg-danger-soft px-3 py-2 text-small text-danger"
            >
              {error}
            </p>
          )}

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={onClose}
              disabled={pending}
            >
              Annuler
            </Button>
            <Button type="submit" disabled={pending}>
              {pending
                ? "Enregistrement…"
                : editing
                  ? "Enregistrer"
                  : "Créer le compte"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
