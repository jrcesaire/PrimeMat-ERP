/**
 * Actions de masse du catalogue par site.
 *
 * Deux portes, jamais de raccourci silencieux : **une catégorie entière**
 * (descendance incluse, côté serveur) ou **la sélection courante**. Chacune
 * demande confirmation en annonçant ce qu'elle va toucher et rappelle que les
 * autres établissements ne bougent pas.
 */
"use client";

import { useState } from "react";
import { ArchiveRestore, PackageMinus } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Modal } from "@/components/ui/modal";
import { bulkMessage, bulkReport } from "@/lib/availability";
import type { AvailabilityResult } from "@/lib/types";

interface Pending {
  isActive: boolean;
  categoryId: number | null;
  target: string;
  count: number | null;
}

export function BulkBar({
  categories,
  selectedIds,
  onRun,
  pending,
  report,
}: {
  categories: { id: number; name: string }[];
  selectedIds: number[];
  onRun: (payload: {
    isActive: boolean;
    categoryId: number | null;
    productIds: number[];
  }) => void;
  pending: boolean;
  report: { result: AvailabilityResult; isActive: boolean } | null;
}) {
  const [categoryId, setCategoryId] = useState("");
  const [confirm, setConfirm] = useState<Pending | null>(null);

  const category = categories.find((item) => String(item.id) === categoryId);
  const selectedCount = selectedIds.length;

  const submit = () => {
    if (!confirm) return;
    onRun({
      isActive: confirm.isActive,
      categoryId: confirm.categoryId,
      productIds: confirm.categoryId === null ? selectedIds : [],
    });
    setConfirm(null);
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Action de masse</CardTitle>
      </CardHeader>

      <div className="flex flex-col gap-3">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
          <div className="flex flex-1 flex-col gap-1.5">
            <Label htmlFor="bulk-category">Toute une catégorie</Label>
            <select
              id="bulk-category"
              className="h-10 rounded-control border border-line bg-surface px-3 text-body text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
              value={categoryId}
              onChange={(event) => setCategoryId(event.target.value)}
            >
              <option value="">Choisir une catégorie…</option>
              {categories.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
            <p className="text-small text-faint">
              La descendance de la catégorie est incluse.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="secondary"
              disabled={!category}
              onClick={() =>
                category &&
                setConfirm({
                  isActive: false,
                  categoryId: category.id,
                  target: `la catégorie ${category.name}`,
                  count: null,
                })
              }
            >
              <PackageMinus className="h-4 w-4" aria-hidden="true" />
              Retirer
            </Button>
            <Button
              variant="ghost"
              disabled={!category}
              onClick={() =>
                category &&
                setConfirm({
                  isActive: true,
                  categoryId: category.id,
                  target: `la catégorie ${category.name}`,
                  count: null,
                })
              }
            >
              <ArchiveRestore className="h-4 w-4" aria-hidden="true" />
              Réactiver
            </Button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
          <p className="text-small text-muted">
            {selectedCount === 0
              ? "Aucun produit sélectionné sur cette page."
              : `${selectedCount} produit(s) sélectionné(s) sur cette page.`}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="secondary"
              disabled={selectedCount === 0}
              onClick={() =>
                setConfirm({
                  isActive: false,
                  categoryId: null,
                  target: "la sélection",
                  count: selectedCount,
                })
              }
            >
              Retirer la sélection
            </Button>
            <Button
              variant="ghost"
              disabled={selectedCount === 0}
              onClick={() =>
                setConfirm({
                  isActive: true,
                  categoryId: null,
                  target: "la sélection",
                  count: selectedCount,
                })
              }
            >
              Rendre disponible
            </Button>
          </div>
        </div>

        <div aria-live="polite" className="min-h-[20px]">
          {report && (
            <p className="text-small text-success">
              {bulkReport(report.result, report.isActive)}
            </p>
          )}
        </div>
      </div>

      <Modal
        open={confirm !== null}
        onClose={() => setConfirm(null)}
        title={confirm?.isActive ? "Réactiver des produits ?" : "Retirer des produits ?"}
        description={confirm?.target}
        tone="danger"
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setConfirm(null)}>
              Annuler
            </Button>
            <Button variant="destructive" loading={pending} onClick={submit}>
              Confirmer
            </Button>
          </div>
        }
      >
        <p className="text-body text-muted">
          {confirm && bulkMessage(confirm.target, confirm.isActive, confirm.count)}
        </p>
      </Modal>
    </Card>
  );
}
