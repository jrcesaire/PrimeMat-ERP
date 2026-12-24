/**
 * Tableau d'entité unifié (lot L1).
 *
 * Un seul composant pour toutes les listes : colonnes déclaratives, tri,
 * recherche, pagination, état vide et menu d'actions par ligne. Il ne connaît
 * ni les données ni les permissions : la page fournit les lignes, les cellules
 * et (éventuellement) un `RowActions`.
 */
"use client";

import { ArrowDown, ArrowUp, ChevronsUpDown, Search } from "lucide-react";

import { Input } from "@/components/ui/input";
import {
  TableFootBar,
  TableHeadRow,
  TableRow,
  TableShell,
  Td,
  Th,
} from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { RowsSkeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { nextSort, type SortState } from "@/lib/table";

/** Définition d'une colonne. */
export interface EntityColumn<T> {
  /** Clé de tri envoyée à l'API ; sert aussi de clé React. */
  key: string;
  header: string;
  align?: "left" | "right" | "center";
  sortable?: boolean;
  className?: string;
  render: (row: T) => React.ReactNode;
}

interface EntityTableProps<T> {
  columns: EntityColumn<T>[];
  rows: T[];
  rowKey: (row: T) => string | number;
  loading?: boolean;
  error?: string | null;
  emptyLabel?: string;
  onRowClick?: (row: T) => void;
  rowActions?: (row: T) => React.ReactNode;
  sort?: SortState;
  onSortChange?: (sort: SortState) => void;
  search?: string;
  onSearchChange?: (value: string) => void;
  searchPlaceholder?: string;
  toolbar?: React.ReactNode;
  page?: number;
  pageCount?: number;
  total?: number;
  onPageChange?: (page: number) => void;
}

const ALIGN: Record<string, string> = {
  left: "text-left",
  right: "text-right",
  center: "text-center",
};

export function EntityTable<T>({
  columns,
  rows,
  rowKey,
  loading = false,
  error = null,
  emptyLabel = "Aucun résultat.",
  onRowClick,
  rowActions,
  sort,
  onSortChange,
  search,
  onSearchChange,
  searchPlaceholder = "Rechercher…",
  toolbar,
  page,
  pageCount,
  total,
  onPageChange,
}: EntityTableProps<T>) {
  const hasToolbar = onSearchChange !== undefined || toolbar !== undefined;

  return (
    <div className="space-y-3">
      {hasToolbar && (
        <div className="flex flex-wrap items-center gap-2">
          {onSearchChange && (
            <div className="relative w-full max-w-xs">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-faint" />
              <Input
                value={search ?? ""}
                onChange={(event) => onSearchChange(event.target.value)}
                placeholder={searchPlaceholder}
                aria-label={searchPlaceholder}
                className="pl-9"
              />
            </div>
          )}
          <div className="ml-auto flex items-center gap-2">{toolbar}</div>
        </div>
      )}

      {error && <div className="rounded-control bg-danger-soft p-3 text-body text-danger">{error}</div>}

      <TableShell>
        {loading ? (
          <RowsSkeleton />
        ) : rows.length === 0 ? (
          <EmptyState title={emptyLabel} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-body">
              <thead>
                <TableHeadRow>
                  {columns.map((column) => {
                    const sortable = Boolean(column.sortable && onSortChange);
                    const active = sort?.key === column.key;
                    return (
                      <Th
                        key={column.key}
                        className={cn(ALIGN[column.align ?? "left"], column.className)}
                        aria-sort={
                          sortable
                            ? active
                              ? sort?.direction === "asc"
                                ? "ascending"
                                : "descending"
                              : "none"
                            : undefined
                        }
                      >
                        {sortable ? (
                          <button
                            type="button"
                            onClick={() =>
                              onSortChange?.(
                                nextSort(sort ?? { key: null, direction: "asc" }, column.key),
                              )
                            }
                            className="-my-1.5 inline-flex min-h-6 items-center gap-1 py-1.5 uppercase tracking-[0.06em] hover:text-ink"
                          >
                            {column.header}
                            {active ? (
                              sort?.direction === "asc" ? (
                                <ArrowUp className="h-3 w-3" />
                              ) : (
                                <ArrowDown className="h-3 w-3" />
                              )
                            ) : (
                              <ChevronsUpDown className="h-3 w-3 opacity-40" />
                            )}
                          </button>
                        ) : (
                          column.header
                        )}
                      </Th>
                    );
                  })}
                  {rowActions && (
                    <Th className="w-10">
                      <span className="sr-only">Actions</span>
                    </Th>
                  )}
                </TableHeadRow>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <TableRow
                    key={rowKey(row)}
                    onClick={onRowClick ? () => onRowClick(row) : undefined}
                    className={onRowClick ? "cursor-pointer" : undefined}
                  >
                    {columns.map((column) => (
                      <Td
                        key={column.key}
                        className={cn(ALIGN[column.align ?? "left"], column.className)}
                      >
                        {column.render(row)}
                      </Td>
                    ))}
                    {rowActions && (
                      <Td className="w-10 text-right" onClick={(e) => e.stopPropagation()}>
                        {rowActions(row)}
                      </Td>
                    )}
                  </TableRow>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </TableShell>

      {!loading && rows.length > 0 && (
        <TableFootBar
          shown={rows.length}
          total={total}
          page={page}
          pageCount={pageCount}
          onPageChange={onPageChange}
        />
      )}
    </div>
  );
}
