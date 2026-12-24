/**
 * Journal des mouvements de fonds manuels en caisse (Point de Vente).
 * Permet d'enregistrer les dépôts et retraits de fonds non liés à une vente,
 * et d'en consulter l'historique pour une session donnée.
 * Conforme au PRD §4.1.2 §5 — Journal des mouvements de fonds manuels.
 */
"use client";
import { NumberInput } from "@/components/ui/number-input";
import { RowsSkeleton } from "@/components/ui/skeleton";

import { useState } from "react";
import { Plus, ArrowLeft, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  usePosFundMovements,
  useCreatePosFundMovement,
} from "@/hooks/usePosSessions";
import {
  PosFundMovement,
  PosFundMovementCreate,
} from "@/lib/types";
import { formatCurrency, formatDate } from "@/lib/utils";

interface Props {
  sessionId: number | null;
  onBack: () => void;
  /**
   * Session clôturée : consultation seule. Les mouvements impactent le solde
   * théorique du rapport de clôture, qui doit rester figé après clôture.
   */
  readOnly?: boolean;
}

function movementTypeBadge(type: string) {
  return type === "deposit" ? (
    <Badge variant="default" className="text-success border-success/35 bg-success-soft">
      Dépôt
    </Badge>
  ) : (
    <Badge variant="default" className="text-danger border-danger/35 bg-danger-soft">
      Retrait
    </Badge>
  );
}

export function PosFundMovementJournal({ sessionId, onBack, readOnly = false }: Props) {
  const { data: page, isLoading, refetch } = usePosFundMovements(sessionId);
  const createMutation = useCreatePosFundMovement();
  const [openDialog, setOpenDialog] = useState(false);
  const [formData, setFormData] = useState<PosFundMovementCreate>({
    session_id: sessionId ?? 0,
    movement_type: "deposit",
    amount: 0,
    label: "",
    reference: undefined,
    notes: undefined,
  });
  const [saving, setSaving] = useState(false);

  const movements = page?.items ?? [];
  const totalDeposit = movements
    .filter((m) => m.movement_type === "deposit")
    .reduce((sum, m) => sum + m.amount, 0);
  const totalWithdrawal = movements
    .filter((m) => m.movement_type === "withdrawal")
    .reduce((sum, m) => sum + m.amount, 0);

  if (isLoading) {
    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between gap-2">
          <Button variant="outline" size="sm" onClick={onBack}>
            <ArrowLeft className="h-4 w-4" /> Retour
          </Button>
          <h1 className="text-page font-semibold leading-tight text-ink">Mouvements de fonds</h1>
        </div>
        <RowsSkeleton className="mx-auto max-w-lg" />
      </div>
    );
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!formData.label || !formData.label.trim()) return;
    if (!formData.amount || formData.amount <= 0) return;
    setSaving(true);
    try {
      await createMutation.mutateAsync(formData);
      setFormData({
        session_id: sessionId ?? 0,
        movement_type: "deposit",
        amount: 0,
        label: "",
        reference: undefined,
        notes: undefined,
      });
      setOpenDialog(false);
      refetch();
    } finally {
      setSaving(false);
    }
  };
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={onBack}>
            <ArrowLeft className="h-4 w-4" /> Retour
          </Button>
          {/* Bouton simple (et non `DialogTrigger`) : le déclencheur Radix doit
              être enfant de `Dialog`, or la modale est rendue plus bas. */}
          {!readOnly && (
            <Button
              size="sm"
              disabled={!sessionId}
              onClick={() => setOpenDialog(true)}
            >
              <Plus className="h-4 w-4" /> Ajouter un mouvement
            </Button>
          )}
        </div>
        <h1 className="text-page font-semibold leading-tight text-ink">Mouvements de fonds</h1>
      </div>

      {sessionId === null && (
        <div className="p-4 rounded-card bg-warning-soft border border-warning/35 text-warning text-body">
          Sélectionnez une session de caisse pour consulter et ajouter des mouvements de fonds.
        </div>
      )}

      {readOnly && sessionId !== null && (
        <div className="p-4 rounded-card bg-subtle border border-line text-muted text-body">
          Session clôturée : le journal reste consultable, mais aucun mouvement ne peut
          plus y être ajouté.
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Récapitulatif</CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div className="space-y-1">
            <div className="text-micro uppercase tracking-[0.06em] text-muted">Mouvements</div>
            <div className="text-title font-medium">{movements.length}</div>
          </div>
          <div className="space-y-1">
            <div className="text-micro uppercase tracking-[0.06em] text-success">Dépôts totaux</div>
            <div className="text-title font-medium text-success">
              {formatCurrency(totalDeposit)}
            </div>
          </div>
          <div className="space-y-1">
            <div className="text-micro uppercase tracking-[0.06em] text-danger">Retraits totaux</div>
            <div className="text-title font-medium text-danger">
              {formatCurrency(totalWithdrawal)}
            </div>
          </div>
          <div className="space-y-1">
            <div className="text-micro uppercase tracking-[0.06em] text-ink">Solde net</div>
            <div className="text-title font-medium font-bold">
              {formatCurrency(totalDeposit - totalWithdrawal)}
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Historique des mouvements</CardTitle>
        </CardHeader>
        <CardContent>
          {movements.length === 0 ? (
            <p className="p-4 text-center text-body text-muted">
              Aucun mouvement de fonds enregistré pour cette session.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-body">
                <thead>
                  <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
                    <th className="px-4 py-3">Date</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3">Montant</th>
                    <th className="px-4 py-3">Libellé</th>
                    <th className="px-4 py-3 text-right">Par</th>
                  </tr>
                </thead>
                <tbody>
                  {movements.map((m) => (
                    <tr key={m.id} className="border-b border-line">
                      <td className="px-4 py-3 text-muted">
                        {formatDate(m.created_at)}
                      </td>
                      <td className="px-4 py-3">{movementTypeBadge(m.movement_type)}</td>
                      <td className="px-4 py-3 font-medium">
                        {m.movement_type === "deposit" ? "+" : "-"}
                        {formatCurrency(m.amount)}
                      </td>
                      <td className="px-4 py-3 text-ink">
                        {m.label}
                        {m.reference && (
                          <span className="ml-1 text-small text-faint">
                            ({m.reference})
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right text-small text-muted">
                        #{m.created_by ?? "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
      <Dialog open={openDialog} onOpenChange={setOpenDialog}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {formData.movement_type === "deposit"
                ? "Dépôt de fonds"
                : "Retrait de fonds"}
            </DialogTitle>
            <DialogDescription>
              Enregistrez un mouvement de caisse non lié à une vente.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-2">
              <Label>Type de mouvement</Label>
              <div className="grid grid-cols-2 gap-2">
                <Button
                  variant={formData.movement_type === "deposit" ? "default" : "outline"}
                  size="sm"
                  onClick={() =>
                    setFormData({ ...formData, movement_type: "deposit" })
                  }
                >
                  Dépôt
                </Button>
                <Button
                  variant={formData.movement_type === "withdrawal" ? "default" : "outline"}
                  size="sm"
                  onClick={() =>
                    setFormData({ ...formData, movement_type: "withdrawal" })
                  }
                >
                  Retrait
                </Button>
              </div>
            </div>

            <div className="space-y-2">
              <Label htmlFor="sales-pos-posfundmovementjournal-1">Montant</Label>
              <NumberInput id="sales-pos-posfundmovementjournal-1"
                min="0"
                step="0.01"
                value={formData.amount}
                onChange={(v, raw) => setFormData({ ...formData, amount: parseFloat((raw === "" ? "" : String(v))) || 0 })}
                placeholder="0,00"
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="sales-pos-posfundmovementjournal-2">Libellé *</Label>
              <Input id="sales-pos-posfundmovementjournal-2"
                value={formData.label}
                onChange={(e) =>
                  setFormData({ ...formData, label: e.target.value })
                }
                placeholder="Ex: Dépôt de monnaie, Retrait pour change"
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="sales-pos-posfundmovementjournal-3">Référence (optionnelle)</Label>
              <Input id="sales-pos-posfundmovementjournal-3"
                value={formData.reference ?? ""}
                onChange={(e) =>
                  setFormData({ ...formData, reference: e.target.value || undefined })
                }
                placeholder="N° de pièce justificative"
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="sales-pos-posfundmovementjournal-4">Notes</Label>
              <Input id="sales-pos-posfundmovementjournal-4"
                value={formData.notes ?? ""}
                onChange={(e) =>
                  setFormData({ ...formData, notes: e.target.value || undefined })
                }
                placeholder="Observations..."
              />
            </div>

            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setOpenDialog(false)}>
                Annuler
              </Button>
              <Button
                type="submit"
                disabled={saving || !formData.label.trim() || !formData.amount}
              >
                {saving ? (
                  <RefreshCw className="h-4 w-4 animate-spin" />
                ) : (
                  "Enregistrer"
                )}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
