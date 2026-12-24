/**
 * Paramètres — bibliothèque de propriétés du catalogue.
 *
 * Une propriété (Couleur, Épaisseur, Finition…) est réutilisable par tous les
 * produits, mais **jamais appliquée automatiquement** : chaque produit déclare
 * ses propres axes dans son formulaire.
 */
"use client";

import { useState } from "react";
import { Plus, X, Check } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { RowsSkeleton } from "@/components/ui/skeleton";
import { useConfirm, confirmDeleteOptions } from "@/components/ui/confirm";
import { useCurrentUser } from "@/hooks/useAuth";
import {
  useProperties,
  useCreateProperty,
  useUpdateProperty,
  useDeleteProperty,
  useAddPropertyValue,
  useDeletePropertyValue,
} from "@/hooks/useCatalogue";

function detailOf(error: unknown): string | null {
  const detail = (error as { response?: { data?: { detail?: string } } })?.response
    ?.data?.detail;
  return typeof detail === "string" ? detail : null;
}

export function PropertiesTab() {
  const { data: currentUser } = useCurrentUser();
  const permissions = currentUser?.permissions ?? [];
  const isSuperuser = currentUser?.is_superuser === true;
  const canCreate = isSuperuser || permissions.includes("product:create");
  const canEdit = isSuperuser || permissions.includes("product:edit");
  const canDelete = isSuperuser || permissions.includes("product:delete");
  const canView = isSuperuser || permissions.includes("product:view");

  const { data: properties = [], isLoading } = useProperties();
  const createProperty = useCreateProperty();
  const updateProperty = useUpdateProperty();
  const deleteProperty = useDeleteProperty();
  const addValue = useAddPropertyValue();
  const deleteValue = useDeletePropertyValue();
  const confirm = useConfirm();

  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [valuesText, setValuesText] = useState("");
  const [editId, setEditId] = useState<number | null>(null);
  const [editName, setEditName] = useState("");
  const [valueInputs, setValueInputs] = useState<Record<number, string>>({});
  const [error, setError] = useState<string | null>(null);

  const resetForm = () => {
    setName("");
    setValuesText("");
    setShowForm(false);
  };

  const handleCreate = async () => {
    if (!name.trim()) {
      setError("Le nom de la propriété est obligatoire.");
      return;
    }
    try {
      await createProperty.mutateAsync({
        name: name.trim(),
        values: valuesText
          .split(",")
          .map((value) => value.trim())
          .filter(Boolean),
      });
      setError(null);
      resetForm();
    } catch (err) {
      setError(detailOf(err) || "Erreur d'enregistrement.");
    }
  };

  const handleRename = async (propertyId: number) => {
    const label = editName.trim();
    if (!label) return;
    try {
      await updateProperty.mutateAsync({ id: propertyId, data: { name: label } });
      setEditId(null);
      setError(null);
    } catch (err) {
      setError(detailOf(err) || "Erreur de renommage.");
    }
  };

  const handleDelete = async (propertyId: number, propertyName: string) => {
    const { confirmed } = await confirm(
      confirmDeleteOptions(
        `${propertyName} — Supprimer cette propriété ? Les variantes qui l'utilisent seront détachées.`,
      ),
    );
    if (!confirmed) return;
    try {
      await deleteProperty.mutateAsync(propertyId);
      setError(null);
    } catch (err) {
      setError(detailOf(err) || "Erreur de suppression.");
    }
  };

  const handleAddValue = async (propertyId: number) => {
    const raw = (valueInputs[propertyId] ?? "").trim();
    if (!raw) return;
    try {
      await addValue.mutateAsync({ propertyId, value: raw });
      setValueInputs((current) => ({ ...current, [propertyId]: "" }));
      setError(null);
    } catch (err) {
      setError(detailOf(err) || "Erreur d'ajout de valeur.");
    }
  };

  const handleDeleteValue = async (propertyId: number, valueId: number) => {
    try {
      await deleteValue.mutateAsync({ propertyId, valueId });
    } catch (err) {
      setError(detailOf(err) || "Erreur de suppression de valeur.");
    }
  };

  if (!canView) {
    return (
      <Card className="p-6">
        <p className="text-muted">
          Accès réservé aux profils autorisés à consulter le catalogue.
        </p>
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-title font-semibold text-ink">Propriétés</h2>
          <p className="text-body text-muted">
            Bibliothèque réutilisable — aucun attribut n&apos;est appliqué par défaut aux produits.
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
            <Plus className="h-4 w-4" /> Nouvelle propriété
          </Button>
        )}
      </div>

      {error && (
        <div className="rounded-control bg-danger-soft p-3 text-body text-danger">{error}</div>
      )}

      {showForm && canCreate && (
        <Card className="space-y-3 p-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="settings-properties-tab-1" className="mb-1 block text-body font-medium text-muted">Nom *</label>
              <Input id="settings-properties-tab-1"
                value={name}
                onChange={(event) => setName(event.target.value)}
                onKeyDown={(event) => event.key === "Enter" && handleCreate()}
                placeholder="Ex : Couleur"
              />
            </div>
            <div>
              <label htmlFor="settings-properties-tab-2" className="mb-1 block text-body font-medium text-muted">
                Valeurs initiales (séparées par des virgules)
              </label>
              <Input id="settings-properties-tab-2"
                value={valuesText}
                onChange={(event) => setValuesText(event.target.value)}
                onKeyDown={(event) => event.key === "Enter" && handleCreate()}
                placeholder="Rouge, Vert, Bleu"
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
            <Button onClick={handleCreate} disabled={createProperty.isPending}>
              {createProperty.isPending ? "Création…" : "Créer la propriété"}
            </Button>
          </div>
        </Card>
      )}
      <Card className="overflow-x-auto p-0">
        {isLoading ? (
          <RowsSkeleton />
        ) : properties.length === 0 ? (
          <p className="p-10 text-center text-body text-muted">
            Aucune propriété. Créez-en une pour la proposer aux produits.
          </p>
        ) : (
          <table className="w-full text-body">
            <thead className="border-b border-line bg-subtle">
              <tr>
                <th className="px-4 py-3 text-left text-micro font-semibold uppercase text-muted">Propriété</th>
                <th className="px-4 py-3 text-left text-micro font-semibold uppercase text-muted">Valeurs</th>
                <th className="px-4 py-3 text-right text-micro font-semibold uppercase text-muted">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {properties.map((property) => (
                <tr key={property.id} className="align-top hover:bg-subtle">
                  <td className="px-4 py-3">
                    {editId === property.id ? (
                      <div className="flex items-center gap-1">
                        <Input aria-label="Nom"
                          className="h-8 w-40"
                          value={editName}
                          autoFocus
                          onChange={(event) => setEditName(event.target.value)}
                          onKeyDown={(event) => {
                            if (event.key === "Enter") handleRename(property.id);
                            if (event.key === "Escape") setEditId(null);
                          }}
                        />
                        <button
                          type="button"
                          className="rounded p-1 text-success hover:bg-success-soft"
                          title="Valider"
                          onClick={() => handleRename(property.id)}
                        >
                          <Check className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          className="rounded p-1 text-faint hover:bg-subtle"
                          title="Annuler"
                          onClick={() => setEditId(null)}
                        >
                          <X className="h-4 w-4" />
                        </button>
                      </div>
                    ) : (
                      <span className="font-medium text-ink">{property.name}</span>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {property.values.length === 0 && (
                        <span className="text-small text-faint">Aucune valeur</span>
                      )}
                      {property.values.map((value) => (
                        <span
                          key={value.id}
                          className="inline-flex items-center gap-1 rounded-chip bg-subtle px-2 py-0.5 text-small text-ink"
                        >
                          {value.value}
                          {canEdit && (
                            <button
                              type="button"
                              className="text-faint hover:text-danger"
                              title="Retirer cette valeur"
                              onClick={() => handleDeleteValue(property.id, value.id)}
                            >
                              <X className="h-3 w-3" />
                            </button>
                          )}
                        </span>
                      ))}
                      {canEdit && (
                        <>
                          <Input aria-label="Ajouter"
                            className="h-8 w-32"
                            placeholder="Ajouter…"
                            value={valueInputs[property.id] ?? ""}
                            onChange={(event) =>
                              setValueInputs((current) => ({
                                ...current,
                                [property.id]: event.target.value,
                              }))
                            }
                            onKeyDown={(event) => {
                              if (event.key === "Enter") handleAddValue(property.id);
                            }}
                          />
                          <Button
                            size="sm"
                            variant="outline"
                            className="h-8"
                            disabled={!(valueInputs[property.id] ?? "").trim()}
                            onClick={() => handleAddValue(property.id)}
                          >
                            <Plus className="h-3.5 w-3.5" />
                          </Button>
                        </>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap items-center justify-end gap-1">
                      {canEdit && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            setEditId(property.id);
                            setEditName(property.name);
                          }}
                        >
                          Renommer
                        </Button>
                      )}
                      {canDelete && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => handleDelete(property.id, property.name)}
                        >
                          Supprimer
                        </Button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}
