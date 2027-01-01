/**
 * Dernières commandes — tableau compact du tableau de bord.
 *
 * Reprend la carte « Dernières commandes » de la maquette (référence, client,
 * date, montant, statut). Les données viennent de `useOrdersPage()` ; base vide →
 * état vide.
 */
"use client";

import Link from "next/link";
import { ShoppingCart } from "lucide-react";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import {
  TableFootBar,
  TableHeadRow,
  TableRow,
  TableShell,
  Td,
  Th,
} from "@/components/ui/data-table";
import { useOrdersPage } from "@/hooks/useSales";
import { formatCurrency, formatDate, StatusBadge } from "@/lib/utils";

/** Nombre de commandes affichées sur le tableau de bord. */
const LIMIT = 5;

export function RecentOrders() {
  const { data, isLoading } = useOrdersPage({ pageSize: LIMIT });
  const recent = data?.items ?? [];

  return (
    <Card className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-title font-semibold text-ink">Dernières commandes</h2>
        <Link
          href="/dashboard/sales/orders"
          className="py-1 text-body font-medium text-primary hover:underline"
        >
          Voir toutes →
        </Link>
      </div>

      {isLoading ? (
        <div className="h-48 animate-pulse rounded-control bg-subtle" />
      ) : recent.length === 0 ? (
        <EmptyState
          icon={ShoppingCart}
          title="Aucune commande"
          description="Les commandes clients apparaîtront ici dès leur création."
        />
      ) : (
        <TableShell className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <TableHeadRow>
                <Th>Commande</Th>
                <Th>Date</Th>
                <Th className="text-right">Montant</Th>
                <Th>Statut</Th>
              </TableHeadRow>
            </thead>
            <tbody>
              {recent.map((order) => (
                <TableRow key={order.id}>
                  <Td className="font-semibold">{order.reference}</Td>
                  <Td className="text-muted">{formatDate(order.order_date)}</Td>
                  <Td className="text-right font-semibold tabular-nums">
                    {formatCurrency(order.amount_total)}
                  </Td>
                  <Td>
                    <StatusBadge status={order.status} />
                  </Td>
                </TableRow>
              ))}
            </tbody>
          </table>
          <TableFootBar shown={recent.length} total={data?.total ?? 0} />
        </TableShell>
      )}
    </Card>
  );
}