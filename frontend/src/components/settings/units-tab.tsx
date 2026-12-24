/**
 * Paramètres — unités de mesure applicables aux articles.
 *
 * Le code est unique par entreprise ; une unité utilisée par un produit ne peut
 * pas être supprimée (le serveur répond 409) — on la désactive à la place.
 */
"use client";

import { useState } from "react";
import { Plus, Check, X } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { RowsSkeleton } from "@/components/ui/skeleton";
import { useConfirm, confirmDeleteOptions } from "@/components/ui/confirm";
import { useCurrentUser } from "@/hooks/useAuth";
import {
  useUnits,
  useCreateUnit,
  useUpdateUnit,
  useDeleteUnit,
} from "@/hooks/useCatalogue";

function detailOf(error: unknown): string | null {
  const detail = (error as { response?: { data?: { detail?: string } } })?.response
    ?.data?.detail;
  return typeof detail === "string" ? detail : null;
}

export function UnitsTab() {
  const { data: currentUser } = useCurrentUser();
  const permissions = currentUser?.permissions ?? [];
  const isSuperuser = currentUser?.is_superuser === true;
  const canView = isSuperuser || permissions.includes("unit:view");
  const canCreate = isSuperuser || permissions.includes("unit:create");
  const canEdit = isSuperuser || permissions.includes("unit:edit");

  const { data: units = [], isLoading } = useUnits();
  const createUnit = useCreateUnit();
  const updateUnit = useUpdateUnit();
  const deleteUnit = useDeleteUnit();
  const confirm = useConfirm();

  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [symbol, setSymbol] = useState("");
  const [editId, setEditId] = useState<number | null>(null);
  const [editName, setEditName] = useState("");
  const [editCode, setEditCode] = useState("");
  const [editSymbol, setEditSymbol] = useState("");
  const [error, setError] = useState<string | null>(null);

  const resetForm = () => {
    setName("");
    setCode("");
    setSymbol("");
    setShowForm(false);
  };

  const handleCreate = async () => {
    if (!name.trim() || !code.trim()) {
      setError("Le nom et le code sont obligatoires.");
      return;
    }
    try {
      await createUnit.mutateAsync({
        name: name.trim(),
        code: code.trim(),
        symbol: symbol.trim() || null,
      });
      setError(null);
      resetForm();
    } catch (err) {
      setError(detailOf(err) || "Erreur d'enregistrement.");
    }
  };

  const handleSaveEdit = async (unitId: number) => {
    if (!editName.trim() || !editCode.trim()) {
      setError("Le nom et le code sont obligatoires.");
      return;
    }
    try {
      await updateUnit.mutateAsync({
        id: unitId,
        data: {
          name: editName.trim(),
          code: editCode.trim(),
          symbol: editSymbol.trim() || null,
        },
      });
      setEditId(null);
      setError(null);
    } catch (err) {
      setError(detailOf(err) || "Erreur de modification.");
    }
  };

  const handleToggle = async (unitId: number, isActive: boolean) => {
    try {
      await updateUnit.mutateAsync({ id: unitId, data: { is_active: !isActive } });
      setError(null);
    } catch (err) {
      setError(detailOf(err) || "Erreur de modification.");
    }
  };

  const handleDelete = async (unitId: number, unitName: string) => {
    const { confirmed } = await confirm(
      confirmDeleteOptions(`${unitName} — Supprimer cette unité de mesure ?`),
    );
    if (!confirmed) return;
    try {
      await deleteUnit.mutateAsync(unitId);
      setError(null);
    } catch (err) {
      setError(
        detailOf(err) ||
          "Cette unité est utilisée : désactivez-la plutôt que de la supprimer.",
      );
    }
  };

  if (!canView) {
    return (
      <Card className="p-6">
        <p className="text-muted">
          Accès réservé aux profils autorisés à consulter les unités de mesure.
        </p>
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-title font-semibold text-ink">Unités de mesure</h2>
          <p className="text-body text-muted">
            Code unique par entreprise (sac, pièce, mètre, barre, palette…).
          </p>
        </div>
        {canCreate && (
          <Button
            onClick={() => {
              resetForm();
              setShowForm(!showForm);
              setError(null);
            }}
          >
            <Plus className="h-4 w-4" /> Nouvelle unité
          </Button>
        )}
      </div>

      {error && (
        <div className="rounded-control bg-danger-soft p-3 text-body text-danger">{error}</div>
      )}

      {showForm && canCreate && (
        <Card className="space-y-3 p-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label htmlFor="settings-units-tab-1" className="mb-1 block text-body font-medium text-muted">Nom *</label>
              <Input id="settings-units-tab-1"
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="Ex : Sac"
              />
            </div>
            <div>
              <label htmlFor="settings-units-tab-2" className="mb-1 block text-body font-medium text-muted">Code *</label>
              <Input id="settings-units-tab-2"
                value={code}
                onChange={(event) => setCode(event.target.value.toUpperCase())}
                placeholder="Ex : SAC"
              />
            </div>
            <div>
              <label htmlFor="settings-units-tab-3" className="mb-1 block text-body font-medium text-muted">Symbole</label>
              <Input id="settings-units-tab-3"
                value={symbol}
                onChange={(event) => setSymbol(event.target.value)}
                placeholder="Ex : sac"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button
              variant="outline"
              onClick={() => {
                resetForm();
                setError(null);
              }}
            >
              Annuler
            </Button>
            <Button onClick={handleCreate} disabled={createUnit.isPending}>
              {createUnit.isPending ? "Création…" : "Créer l'unité"}
            </Button>
          </div>
        </Card>
      )}
      <Card className="overflow-x-auto p-0">
        {isLoading ? (
          <RowsSkeleton />
        ) : units.length === 0 ? (
          <p className="p-10 text-center text-body text-muted">
            Aucune unité de mesure. Créez la première.
          </p>
        ) : (
          <table className="w-full text-body">
            <thead className="border-b border-line bg-subtle">
              <tr>
                <th className="px-4 py-3 text-left text-micro font-semibold uppercase text-muted">Nom</th>
                <th className="px-4 py-3 text-left text-micro font-semibold uppercase text-muted">Code</th>
                <th className="px-4 py-3 text-left text-micro font-semibold uppercase text-muted">Symbole</th>
                <th className="px-4 py-3 text-left text-micro font-semibold uppercase text-muted">Statut</th>
                <th className="px-4 py-3 text-right text-micro font-semibold uppercase text-muted">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {units.map((unit) => {
                const editing = editId === unit.id;
                return (
                  <tr key={unit.id} className="align-middle hover:bg-subtle">
                    <td className="px-4 py-2.5">
                      {editing ? (
                        <Input aria-label="Nom"
                          className="h-8 w-36"
                          value={editName}
                          autoFocus
                          onChange={(event) => setEditName(event.target.value)}
                        />
                      ) : (
                        <span className="font-medium text-ink">{unit.name}</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5">
                      {editing ? (
                        <Input aria-label="Code"
                          className="h-8 w-24 font-mono"
                          value={editCode}
                          onChange={(event) => setEditCode(event.target.value.toUpperCase())}
                        />
                      ) : (
                        <span className="font-mono text-small text-muted">{unit.code}</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5">
                      {editing ? (
                        <Input aria-label="Symbole"
                          className="h-8 w-24"
                          value={editSymbol}
                          onChange={(event) => setEditSymbol(event.target.value)}
                        />
                      ) : (
                        <span className="text-muted">{unit.symbol ?? "—"}</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5">
                      <span
                        className={
                          unit.is_active
                            ? "rounded-chip bg-success-soft px-2 py-0.5 text-tiny font-medium text-success"
                            : "rounded-chip bg-subtle px-2 py-0.5 text-tiny font-medium text-muted"
                        }
                      >
                        {unit.is_active ? "Actif" : "Inactif"}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">
                      <div className="flex flex-wrap items-center justify-end gap-1">
                        {editing ? (
                          <>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => handleSaveEdit(unit.id)}
                            >
                              <Check className="h-3.5 w-3.5" /> Valider
                            </Button>
                            <Button size="sm" variant="outline" onClick={() => setEditId(null)}>
                              <X className="h-3.5 w-3.5" /> Annuler
                            </Button>
                          </>
                        ) : (
                          <>
                            {canEdit && (
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => {
                                  setEditId(unit.id);
                                  setEditName(unit.name);
                                  setEditCode(unit.code);
                                  setEditSymbol(unit.symbol ?? "");
                                }}
                              >
                                Modifier
                              </Button>
                            )}
                            {canEdit && (
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => handleToggle(unit.id, unit.is_active)}
                              >
                                {unit.is_active ? "Désactiver" : "Activer"}
                              </Button>
                            )}
                            {canEdit && (
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => handleDelete(unit.id, unit.name)}
                              >
                                Supprimer
                              </Button>
                            )}
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}
