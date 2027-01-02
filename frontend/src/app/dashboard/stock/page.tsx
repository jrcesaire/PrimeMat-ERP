/**
 * Page Stock — entrepôts, niveaux (réel / réservé / disponible), mouvements.
 */
"use client";
import { handleApiError } from "@/lib/api/client";
import { useAgencies, usePermission } from "@/hooks/useAuth";
import { Select } from "@/components/ui/select";
import { Field } from "@/components/ui/field";
import { FormDialog } from "@/components/ui/form-dialog";
import { NumberInput } from "@/components/ui/number-input";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EntityTable, type EntityColumn } from "@/components/ui/entity-table";
import { Input } from "@/components/ui/input";
import {
  useWarehouses,
  useStockLevelsPage,
  useStockMovements,
  useCreateWarehouse,
  useUpdateWarehouse,
  useCreateMovement,
} from "@/hooks/useStock";
import { useProducts } from "@/hooks/useCatalogue";
import { NO_SORT, type SortState } from "@/lib/table";
import type { StockLevel, Warehouse } from "@/lib/types";
import { formatNumber } from "@/lib/utils";
import { selectable } from "@/lib/archive";

/** Taille de page de la liste des niveaux (alignée sur les autres listes). */
const LEVEL_PAGE_SIZE = 20;

export default function StockPage() {
  const router = useRouter();
  const { data: warehouses = [] } = useWarehouses();
  const { data: movements = [] } = useStockMovements(0, 30);
  const { data: products = [] } = useProducts();
  const { data: agencies = [] } = useAgencies();
  const createWarehouse = useCreateWarehouse();
  const updateWarehouse = useUpdateWarehouse();
  const createMovement = useCreateMovement();

  const can = usePermission();
  const [form, setForm] = useState<"warehouse" | "movement" | null>(null);
  const openForm = (next: "warehouse" | "movement") => {
    setError(null);
    setForm(next);
  };
  const closeForm = (open: boolean) => !open && setForm(null);

  const [whEdited, setWhEdited] = useState<Warehouse | null>(null);
  const [whName, setWhName] = useState("");
  const [whAgency, setWhAgency] = useState<number | null>(null);
  const openWarehouse = (warehouse: Warehouse | null) => {
    setWhEdited(warehouse);
    setWhName(warehouse?.name ?? "");
    setWhAgency(warehouse?.agency_id ?? null);
    openForm("warehouse");
  };
  const [mvProduct, setMvProduct] = useState<number | null>(null);
  const [mvWarehouse, setMvWarehouse] = useState<number | null>(null);
  const [mvQty, setMvQty] = useState(0);
  const [mvType, setMvType] = useState("in");
  const [error, setError] = useState<string | null>(null);

  // Liste des niveaux : recherche, tri et pagination côté serveur (lot L1)
  const [levelSearch, setLevelSearch] = useState("");
  const [levelQuery, setLevelQuery] = useState("");
  const [levelSort, setLevelSort] = useState<SortState>(NO_SORT);
  const [levelPage, setLevelPage] = useState(1);

  const { data: levelPageData, isLoading: loadingLevelPage } = useStockLevelsPage({
    page: levelPage,
    pageSize: LEVEL_PAGE_SIZE,
    q: levelQuery,
    sort: levelSort.key,
    order: levelSort.direction,
  });

  useEffect(() => {
    const timer = setTimeout(() => {
      setLevelQuery(levelSearch.trim());
      setLevelPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [levelSearch]);

  useEffect(() => {
    setLevelPage(1);
  }, [levelSort.key, levelSort.direction]);

  const levelRows = levelPageData?.items ?? [];
  const levelTotal = levelPageData?.total ?? 0;
  const levelPageCount = Math.max(1, Math.ceil(levelTotal / LEVEL_PAGE_SIZE));

  const levelColumns: EntityColumn<StockLevel>[] = [
    {
      key: "product",
      header: "Produit",
      sortable: true,
      render: (level) => (
        <div className="min-w-0">
          <p className="truncate text-body font-medium text-ink">
            {level.product_name ?? `Produit #${level.product_id}`}
          </p>
          {level.product_reference && (
            <p className="truncate tabular-nums text-tiny text-faint">
              {level.product_reference}
            </p>
          )}
        </div>
      ),
    },
    {
      key: "warehouse",
      header: "Entrepôt",
      sortable: true,
      render: (level) =>
        level.warehouse_name ?? warehouses.find((w) => w.id === level.warehouse_id)?.name ?? "—",
    },
    {
      key: "quantity_on_hand",
      header: "Réel",
      align: "right",
      sortable: true,
      render: (level) => (
        <span className="tabular-nums text-ink">{formatNumber(level.quantity_on_hand)}</span>
      ),
    },
    {
      key: "reserved",
      header: "Réservé",
      align: "right",
      render: (level) => (
        <span className="tabular-nums text-warning">
          {formatNumber(level.quantity_reserved)}
        </span>
      ),
    },
    {
      key: "available",
      header: "Disponible",
      align: "right",
      sortable: true,
      render: (level) => (
        <span
          className={`tabular-nums font-semibold ${
            level.available <= 0 ? "text-danger" : "text-success"
          }`}
        >
          {formatNumber(level.available)}
        </span>
      ),
    },
  ];

  const productName = (id: number) =>
    products.find((p) => p.id === id)?.name ?? `Produit #${id}`;

  const handleSaveWarehouse = async () => {
    setError(null);
    if (!whName.trim()) return setError("Le nom de l'entrepôt est obligatoire.");
    try {
      const values = { name: whName.trim(), agency_id: whAgency };
      if (whEdited) await updateWarehouse.mutateAsync({ id: whEdited.id, ...values });
      else await createWarehouse.mutateAsync(values);
      setForm(null);
    } catch (err) {
      setError(handleApiError(err).message);
    }
  };

  const handleAddMovement = async () => {
    setError(null);
    if (!mvProduct || !mvWarehouse || mvQty <= 0)
      return setError("Produit, entrepôt et quantité > 0 requis.");
    try {
      await createMovement.mutateAsync({
        movement_type: mvType === "in" ? "inbound" : "outbound",
        warehouse_id: mvWarehouse,
        product_id: mvProduct,
        quantity: mvQty,
      });
      setMvQty(0);
      setForm(null);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Erreur mouvement de stock");
    }
  };

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-page font-semibold leading-tight text-ink">Stock</h1>
          <p className="text-body text-muted">Entrepôts, niveaux et mouvements</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {can("warehouse:create") && (
            <Button variant="outline" onClick={() => openWarehouse(null)}>
              Ajouter un entrepôt
            </Button>
          )}
          {can("stock_movement:create") && (
            <Button onClick={() => openForm("movement")}>Nouveau mouvement</Button>
          )}
        </div>
      </div>

      {/* Entrepôts */}
      <Card className="p-4">
        <h2 className="mb-3 font-semibold text-ink">Entrepôts</h2>
        <div className="flex flex-wrap items-center gap-2">
          {warehouses.map((w) => {
            const label = (
              <>
                <span className="text-ink">{w.name}</span>
                <span className="text-muted"> · {w.agency_name ?? "Commun"}</span>
              </>
            );
            return can("warehouse:edit") ? (
              <button
                key={w.id}
                type="button"
                title={`Modifier ${w.name}`}
                onClick={() => openWarehouse(w)}
                className="rounded-full bg-subtle px-3 py-1 text-body hover:bg-primary-soft"
              >
                {label}
              </button>
            ) : (
              <span key={w.id} className="rounded-full bg-subtle px-3 py-1 text-body">
                {label}
              </span>
            );
          })}
          {warehouses.length === 0 && (
            <p className="text-body text-muted">Aucun entrepôt.</p>
          )}
        </div>
      </Card>

      <FormDialog
        open={form === "warehouse"}
        onOpenChange={closeForm}
        title={whEdited ? "Modifier l'entrepôt" : "Ajouter un entrepôt"}
        size="sm"
        error={error}
        pending={createWarehouse.isPending || updateWarehouse.isPending}
        submitLabel={whEdited ? "Enregistrer" : "Ajouter"}
        onSubmit={handleSaveWarehouse}
      >
        <Field label="Nom" required>
          {({ id }) => (
            <Input
              id={id}
              value={whName}
              onChange={(e) => setWhName(e.target.value)}
              placeholder="Ex. : Dépôt Yopougon"
            />
          )}
        </Field>
        <Field
          label="Succursale"
          hint="Ses ventes puisent d'abord ici, puis dans les entrepôts communs et les autres."
        >
          {({ id, describedBy }) => (
            <Select
              id={id}
              aria-describedby={describedBy}
              value={whAgency ?? ""}
              onChange={(e) => setWhAgency(e.target.value ? Number(e.target.value) : null)}
            >
              <option value="">Commun à toutes les succursales</option>
              {whEdited?.agency_id && !agencies.some((a) => a.id === whEdited.agency_id) && (
                <option value={whEdited.agency_id}>{whEdited.agency_name}</option>
              )}
              {agencies.map((a) => (
                <option key={a.id} value={a.id}>{a.name}</option>
              ))}
            </Select>
          )}
        </Field>
      </FormDialog>

      <FormDialog
        open={form === "movement"}
        onOpenChange={closeForm}
        title="Nouveau mouvement de stock"
        error={error}
        pending={createMovement.isPending}
        submitLabel="Enregistrer le mouvement"
        onSubmit={handleAddMovement}
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Type de mouvement">
            {({ id }) => (
              <Select id={id} value={mvType} onChange={(e) => setMvType(e.target.value)}>
                <option value="in">Entrée</option>
                <option value="out">Sortie</option>
              </Select>
            )}
          </Field>
          <Field label="Quantité" required>
            {({ id }) => (
              <NumberInput
                id={id}
                min={0}
                value={mvQty || ""}
                onChange={(v) => setMvQty(v)}
                placeholder="0"
              />
            )}
          </Field>
          <Field label="Produit" required className="sm:col-span-2">
            {({ id }) => (
              <Select
                id={id}
                value={mvProduct ?? ""}
                onChange={(e) => setMvProduct(e.target.value ? Number(e.target.value) : null)}
              >
                <option value="">— Produit —</option>
                {selectable(products, mvProduct).map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="Entrepôt" required className="sm:col-span-2">
            {({ id }) => (
              <Select
                id={id}
                value={mvWarehouse ?? ""}
                onChange={(e) => setMvWarehouse(e.target.value ? Number(e.target.value) : null)}
              >
                <option value="">— Entrepôt —</option>
                {warehouses.map((w) => (
                  <option key={w.id} value={w.id}>{w.name}</option>
                ))}
              </Select>
            )}
          </Field>
        </div>
      </FormDialog>

      {/* Niveaux */}
      <div className="space-y-3">
        <h2 className="font-semibold text-ink">Niveaux de stock</h2>
        <EntityTable
          columns={levelColumns}
          rows={levelRows}
          rowKey={(level) => level.id}
          loading={loadingLevelPage}
          emptyLabel="Aucun niveau de stock ne correspond à cette recherche."
          onRowClick={(level) => router.push(`/dashboard/catalogue/${level.product_id}`)}
          sort={levelSort}
          onSortChange={setLevelSort}
          search={levelSearch}
          onSearchChange={setLevelSearch}
          searchPlaceholder="Rechercher un produit (nom ou référence)…"
          page={levelPage}
          pageCount={levelPageCount}
          total={levelTotal}
          onPageChange={setLevelPage}
        />
      </div>

      {/* Derniers mouvements */}
      <Card className="overflow-hidden p-0">
        <h2 className="px-4 pt-4 font-semibold text-ink">Derniers mouvements</h2>
        {movements.length === 0 ? (
          <p className="p-10 text-center text-body text-muted">Aucun mouvement.</p>
        ) : (
          <table className="mt-3 w-full text-body">
            <thead>
              <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Produit</th>
                <th className="px-4 py-3 text-right">Quantité</th>
              </tr>
            </thead>
            <tbody>
              {movements.map((m) => (
                <tr
                  key={m.id}
                  onClick={() => router.push(`/dashboard/catalogue/${m.product_id}`)}
                  className="cursor-pointer border-b border-line hover:bg-subtle"
                >
                  <td className="px-4 py-3 text-muted">{new Date(m.created_at).toLocaleString("fr-FR")}</td>
                  <td className="px-4 py-3">
                    <span className="inline-flex rounded-full bg-subtle px-2.5 py-0.5 text-small font-medium text-muted">
                      {m.movement_type}
                    </span>
                  </td>
                  <td className="px-4 py-3">{productName(m.product_id)}</td>
                  <td className={`px-4 py-3 text-right font-semibold ${m.quantity >= 0 ? "text-success" : "text-danger"}`}>
                    {m.quantity > 0 ? "+" : ""}{m.quantity}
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
