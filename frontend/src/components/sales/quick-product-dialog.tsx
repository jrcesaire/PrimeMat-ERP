/**
 * Dialog « Ajout rapide de produit ».
 *
 * Utilisé lorsque l'utilisateur cherche un produit introuvable (POS ou
 * lignes de devis/commande) : création minimale (nom + prix de vente),
 * la référence étant générée automatiquement par le backend.
 */
"use client";
import { Field } from "@/components/ui/field";
import { FormDialog } from "@/components/ui/form-dialog";
import { NumberInput } from "@/components/ui/number-input";

import { useState } from "react";
import { Input } from "@/components/ui/input";
import { useCreateProduct } from "@/hooks/useCatalogue";
import type { Product } from "@/lib/types";

interface Props {
  initialName: string;
  onClose: () => void;
  onCreated: (p: Product) => void;
}

export function QuickProductDialog({ initialName, onClose, onCreated }: Props) {
  const createProduct = useCreateProduct();
  const [name, setName] = useState(initialName);
  const [price, setPrice] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const save = async () => {
    if (!name.trim()) return setError("Le nom est obligatoire.");
    if (!(Number(price) > 0)) return setError("Saisissez un prix de vente valide.");
    setBusy(true);
    setError(null);
    try {
      const product = await createProduct.mutateAsync({
        name: name.trim(),
        selling_price: Number(price),
        status: "active",
      } as Partial<Product>);
      onCreated(product);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Erreur lors de la création du produit.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <FormDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title="Ajout rapide de produit"
      description="La référence est générée automatiquement. Complétez la fiche plus tard dans le Catalogue."
      size="sm"
      error={error}
      pending={busy}
      submitLabel="Créer et ajouter"
      onSubmit={save}
    >
      <Field label="Nom" required>
        {({ id }) => (
          <Input id={id} value={name} onChange={(e) => setName(e.target.value)} />
        )}
      </Field>
      <Field label="Prix de vente" required>
        {({ id }) => (
          <NumberInput
            id={id}
            min={0}
            value={price}
            onChange={(v, raw) => setPrice(raw === "" ? "" : String(v))}
            placeholder="0"
          />
        )}
      </Field>
    </FormDialog>
  );
}
