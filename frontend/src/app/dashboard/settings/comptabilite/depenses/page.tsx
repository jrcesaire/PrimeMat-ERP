/**
 * Paramètres — catégories de dépenses, leur compte, et accord d'un responsable.
 */
"use client";

import { useEffect, useState } from "react";

import { SettingsSectionHeader } from "@/components/settings/settings-section-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { confirmDeleteOptions, useConfirm } from "@/components/ui/confirm";
import { Field } from "@/components/ui/field";
import { FormDialog } from "@/components/ui/form-dialog";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { NumberInput } from "@/components/ui/number-input";
import { Select } from "@/components/ui/select";
import { RowsSkeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { usePermission } from "@/hooks/useAuth";
import {
  useCategoryActions,
  useChargeAccounts,
  useExpenseCategories,
  useExpenseOptions,
  type CategoryInput,
} from "@/hooks/useExpenses";
import { groupCategories, serverMessage, type ExpenseCategory } from "@/lib/expenses";

const EMPTY: CategoryInput = { name: "", group_name: "", account_code: "", is_active: true };

export default function ExpenseSettingsPage() {
  const canEdit = usePermission()("account:edit");
  const { data: categories = [], isLoading, error: loadError } = useExpenseCategories();
  const { save, remove, setApproval } = useCategoryActions();
  const confirm = useConfirm();

  const [editing, setEditing] = useState<{ id?: number; usage: number } | null>(null);
  const [draft, setDraft] = useState<CategoryInput>(EMPTY);
  const [error, setError] = useState<string | null>(null);
  const { data: accounts = [] } = useChargeAccounts(editing !== null);
  const groups = groupCategories(categories);
  const set = (changes: Partial<CategoryInput>) =>
    setDraft((current) => ({ ...current, ...changes }));

  const open = (category?: ExpenseCategory) => {
    setError(null);
    setDraft(category ?? EMPTY);
    setEditing({ id: category?.id, usage: category?.usage ?? 0 });
  };
  const submit = async () => {
    const data: CategoryInput = {
      name: draft.name.trim(),
      group_name: draft.group_name.trim() || "Divers",
      account_code: draft.account_code,
      is_active: draft.is_active,
    };
    if (!data.name) return setError("Indiquez le nom de la catégorie.");
    if (!data.account_code) return setError("Choisissez le compte de charge.");
    try {
      await save.mutateAsync({ id: editing?.id, data });
      setEditing(null);
    } catch (failure) {
      setError(serverMessage(failure, "L'enregistrement a échoué."));
    }
  };
  const handleDelete = async (category: ExpenseCategory) => {
    const { confirmed } = await confirm(confirmDeleteOptions(category.name));
    if (!confirmed) return;
    setError(null);
    try {
      await remove.mutateAsync(category.id);
    } catch (failure) {
      setError(serverMessage(failure, "La suppression a échoué."));
    }
  };

  return (
    <div className="space-y-6">
      <SettingsSectionHeader
        title="Catégories de dépenses"
        description="Chaque catégorie envoie ses dépenses vers un compte de charge du plan comptable."
      />

      <Approval
        canEdit={canEdit}
        pending={setApproval.isPending}
        onSave={(amount) => setApproval.mutateAsync(amount)}
      />

      {error && !editing && <Notice tone="danger">{error}</Notice>}
      {loadError && <Notice tone="danger">Les catégories n&apos;ont pas pu être chargées.</Notice>}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-title font-semibold text-ink">{categories.length} catégories</h2>
        {canEdit && <Button onClick={() => open()}>Nouvelle catégorie</Button>}
      </div>

      <Card className="overflow-x-auto p-0">
        {isLoading ? (
          <RowsSkeleton />
        ) : (
          <table className="w-full text-body">
            <thead>
              <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
                <th scope="col" className="px-4 py-3 font-semibold">Catégorie</th>
                <th scope="col" className="px-4 py-3 font-semibold">Compte de charge</th>
                <th scope="col" className="px-4 py-3 text-right font-semibold">Dépenses</th>
                {canEdit && <th scope="col" className="px-4 py-3"><span className="sr-only">Actions</span></th>}
              </tr>
            </thead>
            {groups.map(([group, rows]) => (
              <tbody key={group}>
                <tr className="border-b border-line bg-subtle">
                  <th
                    scope="rowgroup"
                    colSpan={canEdit ? 4 : 3}
                    className="px-4 py-2 text-left text-small font-semibold text-muted"
                  >
                    {group}
                  </th>
                </tr>
                {rows.map((category) => (
                  <tr key={category.id} className="border-b border-line">
                    <td className="px-4 py-2.5 text-ink">
                      {category.name}
                      {!category.is_active && (
                        <Badge variant="neutral" className="ml-2">Désactivée</Badge>
                      )}
                    </td>
                    <td className="px-4 py-2.5">
                      <span className="font-medium tabular-nums text-ink">{category.account_code}</span>{" "}
                      <span className="text-muted">{category.account_name}</span>
                    </td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-muted">{category.usage}</td>
                    {canEdit && (
                      <td className="px-4 py-2.5">
                        <div className="flex justify-end gap-2">
                          <Button
                            size="sm"
                            variant="outline"
                            aria-label={`Modifier ${category.name}`}
                            onClick={() => open(category)}
                          >
                            Modifier
                          </Button>
                          {category.usage === 0 && (
                            <Button
                              size="sm"
                              variant="outline"
                              className="text-danger hover:bg-danger-soft"
                              aria-label={`Supprimer ${category.name}`}
                              disabled={remove.isPending}
                              onClick={() => handleDelete(category)}
                            >
                              Supprimer
                            </Button>
                          )}
                        </div>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            ))}
          </table>
        )}
      </Card>

      <FormDialog
        open={editing !== null}
        onOpenChange={(next) => !next && setEditing(null)}
        title={editing?.id ? "Modifier la catégorie" : "Nouvelle catégorie"}
        error={error}
        pending={save.isPending}
        onSubmit={submit}
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Nom" required>
            {({ id }) => (
              <Input
                id={id}
                value={draft.name}
                maxLength={80}
                onChange={(event) => set({ name: event.target.value })}
              />
            )}
          </Field>
          <Field label="Groupe">
            {({ id }) => (
              <>
                <Input
                  id={id}
                  value={draft.group_name}
                  maxLength={80}
                  list="expense-groups"
                  placeholder="Divers"
                  onChange={(event) => set({ group_name: event.target.value })}
                />
                <datalist id="expense-groups">
                  {groups.map(([group]) => <option key={group} value={group} />)}
                </datalist>
              </>
            )}
          </Field>
          <Field
            label="Compte de charge"
            required
            hint={
              editing?.usage
                ? "Les dépenses déjà enregistrées gardent leur compte actuel."
                : "Les comptes de paie, d'achats et d'immobilisations n'apparaissent pas."
            }
            className="sm:col-span-2"
          >
            {({ id, describedBy }) => (
              <Select
                id={id}
                aria-describedby={describedBy}
                value={draft.account_code}
                onChange={(event) => set({ account_code: event.target.value })}
              >
                <option value="" disabled>Choisir…</option>
                {draft.account_code &&
                  !accounts.some((account) => account.code === draft.account_code) && (
                    <option value={draft.account_code}>{draft.account_code}</option>
                  )}
                {accounts.map((account) => (
                  <option key={account.code} value={account.code}>
                    {account.code} — {account.name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <label className="flex items-center gap-3 text-body text-ink sm:col-span-2">
            <Switch
              checked={draft.is_active}
              onCheckedChange={(is_active) => set({ is_active })}
              label="Proposer cette catégorie dans les nouvelles dépenses"
            />
            Proposer cette catégorie dans les nouvelles dépenses
          </label>
        </div>
      </FormDialog>
    </div>
  );
}

function Approval({
  canEdit,
  pending,
  onSave,
}: {
  canEdit: boolean;
  pending: boolean;
  onSave: (amount: number) => Promise<unknown>;
}) {
  const { data: options } = useExpenseOptions();
  const saved = options?.approval_threshold ?? 0;
  const [active, setActive] = useState(false);
  const [amount, setAmount] = useState(0);
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  useEffect(() => {
    setActive(saved > 0);
    setAmount(saved);
  }, [saved]);

  const next = active ? amount : 0;
  const submit = async () => {
    try {
      await onSave(Math.round(next));
      setMessage({ tone: "success", text: "Réglage enregistré." });
    } catch (failure) {
      setMessage({ tone: "danger", text: serverMessage(failure, "L'enregistrement a échoué.") });
    }
  };

  return (
    <Card className="space-y-4 p-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-title font-semibold text-ink">Accord d&apos;un responsable</h2>
          <p className="mt-1 text-body text-muted">
            Au-delà d&apos;un montant, la dépense n&apos;est comptabilisée qu&apos;après
            l&apos;accord d&apos;un manager ou d&apos;un administrateur.
          </p>
        </div>
        <Switch
          checked={active}
          disabled={!canEdit || !options}
          onCheckedChange={(value) => {
            setMessage(null);
            setActive(value);
          }}
          label="Demander l'accord d'un responsable"
        />
      </div>
      {active && (
        <Field label="Demander l'accord au-delà de" required className="max-w-xs">
          {({ id }) => (
            <NumberInput
              id={id}
              min={0}
              disabled={!canEdit}
              value={amount || ""}
              placeholder="Ex. : 100000"
              onChange={(value) => {
                setMessage(null);
                setAmount(value);
              }}
            />
          )}
        </Field>
      )}
      {message && <Notice tone={message.tone}>{message.text}</Notice>}
      {canEdit && Math.round(next) !== saved && (
        <Button loading={pending} disabled={active && !(amount >= 1)} onClick={submit}>
          Enregistrer
        </Button>
      )}
    </Card>
  );
}
