/**
 * Page Trésorerie — comptes de trésorerie (banque, caisse, mobile money).
 *
 * Chaque compte est rattaché à un compte du plan comptable OHADA (521 banque,
 * 571 caisse...) : c'est ce rattachement qui permet le rapprochement entre les
 * lignes d'un relevé et les écritures publiées. Création et modification
 * passent par la même fenêtre (`TreasuryAccountDialog`), qui permet aussi de
 * désactiver un compte sans perdre ses relevés. Le détail d'un compte
 * (relevés + rapprochement) est sur `/dashboard/treasury/[id]`.
 */
"use client";

import { useState } from "react";
import Link from "next/link";
import { Card, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { confirmDeleteOptions, useConfirm } from "@/components/ui/confirm";
import { TreasuryAccountDialog } from "@/components/treasury/treasury-account-dialog";
import {
  useDeleteTreasuryAccount,
  useTreasuryAccounts,
} from "@/hooks/useTreasury";
import type { TreasuryAccount } from "@/lib/types";

/** Message d'erreur renvoyé par l'API (`detail` FastAPI), sinon repli. */
function errMsg(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: string } } })
    ?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

export default function TreasuryPage() {
  // `null` = fenêtre fermée ; `account: null` = création, sinon modification.
  const [dialog, setDialog] = useState<{ account: TreasuryAccount | null } | null>(
    null,
  );
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Les comptes désactivés restent listés : ils conservent leurs relevés.
  const { data: accounts = [], isLoading } = useTreasuryAccounts(false);
  const deleteAccount = useDeleteTreasuryAccount();
  const confirm = useConfirm();

  const openCreate = () => {
    setError(null);
    setNotice(null);
    setDialog({ account: null });
  };

  const openEdit = (account: TreasuryAccount) => {
    setError(null);
    setNotice(null);
    setDialog({ account });
  };

  const handleDelete = async (id: number, name: string) => {
    setError(null);
    setNotice(null);
    const { confirmed } = await confirm(confirmDeleteOptions(name));
    if (!confirmed) return;
    try {
      await deleteAccount.mutateAsync(id);
    } catch (err: unknown) {
      setError(errMsg(err, "Impossible de supprimer ce compte."));
    }
  };

  const activeCount = accounts.filter((a) => a.is_active).length;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-page font-semibold leading-tight text-ink">Trésorerie</h1>
          <p className="text-body text-muted">
            Comptes de banque, de caisse et de mobile money — relevés et
            rapprochement bancaire
          </p>
        </div>
        <Button onClick={openCreate}>Nouveau compte</Button>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-control border border-danger/35 bg-danger-soft px-4 py-3 text-body text-danger"
        >
          {error}
        </div>
      )}
      {notice && (
        <div
          role="status"
          className="rounded-control border border-success/35 bg-success-soft px-4 py-3 text-body text-success"
        >
          {notice}
        </div>
      )}

      <div className="grid gap-6 sm:grid-cols-3">
        <Card>
          <CardDescription>Comptes de trésorerie</CardDescription>
          <p className="mt-1 text-page font-semibold leading-tight tabular-nums text-ink">
            {accounts.length}
          </p>
        </Card>
        <Card>
          <CardDescription>Comptes actifs</CardDescription>
          <p className="mt-1 text-page font-semibold leading-tight tabular-nums text-ink">
            {activeCount}
          </p>
        </Card>
        <Card>
          <CardDescription>Comptes désactivés</CardDescription>
          <p className="mt-1 text-page font-semibold leading-tight tabular-nums text-muted">
            {accounts.length - activeCount}
          </p>
        </Card>
      </div>

      <Card className="overflow-x-auto p-0">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
          <div>
            <h2 className="font-semibold text-ink">Comptes</h2>
            <p className="text-small text-muted">
              « Relevés » ouvre les relevés et le rapprochement ; « Modifier »
              change l&apos;intitulé, la banque, la devise ou le statut du compte.
            </p>
          </div>
        </div>
        <table className="w-full text-body">
          <thead>
            <tr className="border-b border-line text-left text-micro font-semibold uppercase tracking-[0.06em] text-muted [&_th]:font-semibold">
              <th className="px-4 py-2">Code</th>
              <th className="px-3 py-2">Libellé</th>
              <th className="px-3 py-2">Compte</th>
              <th className="px-3 py-2">Banque</th>
              <th className="px-3 py-2">N° de compte</th>
              <th className="px-3 py-2">Devise</th>
              <th className="px-3 py-2">Statut</th>
              <th className="px-4 py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {isLoading && (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-faint">
                  Chargement…
                </td>
              </tr>
            )}
            {!isLoading && accounts.length === 0 && (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-faint">
                  Aucun compte de trésorerie — créez un compte de banque, de
                  caisse ou de mobile money pour commencer.
                </td>
              </tr>
            )}
            {accounts.map((a) => (
              <tr key={a.id} className="hover:bg-subtle">
                <td className="px-4 py-2 tabular-nums text-small font-semibold text-muted">
                  {a.code}
                </td>
                <td className="px-3 py-2 font-medium text-ink">{a.name}</td>
                <td className="px-3 py-2 tabular-nums text-small text-muted">
                  {a.account_code}
                </td>
                <td className="px-3 py-2 text-muted">{a.bank_name ?? "—"}</td>
                <td className="px-3 py-2 text-muted">
                  {a.account_number ?? "—"}
                </td>
                <td className="px-3 py-2 text-muted">{a.currency}</td>
                <td className="px-3 py-2">
                  <span
                    className={`rounded px-2 py-0.5 text-small font-medium ${
                      a.is_active
                        ? "bg-success-soft text-success"
                        : "bg-subtle text-muted"
                    }`}
                  >
                    {a.is_active ? "actif" : "désactivé"}
                  </span>
                </td>
                <td className="px-4 py-2">
                  <div className="flex items-center justify-end gap-3">
                    <Link
                      href={`/dashboard/treasury/${a.id}`}
                      className="py-1 text-body font-medium text-primary hover:underline"
                    >
                      Relevés
                    </Link>
                    <button
                      type="button"
                      onClick={() => openEdit(a)}
                      className="py-1 text-body font-medium text-ink hover:underline"
                    >
                      Modifier
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(a.id, a.name)}
                      disabled={deleteAccount.isPending}
                      className="py-1 text-body text-danger hover:underline disabled:opacity-50"
                    >
                      Supprimer
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      {/* Création et modification partagent la même fenêtre. */}
      <TreasuryAccountDialog
        open={dialog !== null}
        account={dialog?.account ?? null}
        onClose={() => setDialog(null)}
        onSaved={(saved, created) =>
          setNotice(
            created
              ? `Compte ${saved.code} créé.`
              : `Compte ${saved.code} mis à jour.`,
          )
        }
      />
    </div>
  );
}
