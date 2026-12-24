/**
 * Liste paginée générique (lot L1).
 *
 * Cinq écrans des Achats affichent la même mécanique — `skip`/`limit`, total
 * dans `X-Total-Count`, tri serveur, filtres optionnels. Plutôt que de copier
 * cinq hooks identiques, on décrit la ressource ; c'est aussi ce qui garantit
 * qu'un correctif (nom d'en-tête, longueur minimale de recherche) s'applique
 * partout d'un coup.
 */
"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";

/** Page de résultats renvoyée par les listes paginées. */
export interface PagedList<T> {
  items: T[];
  total: number;
}

export function usePagedList<T>({
  queryKey,
  endpoint,
  page = 1,
  pageSize = 20,
  search,
  searchParam = "q",
  filters,
  sort,
  order = "desc",
  enabled = true,
}: {
  /** Préfixe de clé React Query — doit rester stable entre deux rendus. */
  queryKey: readonly unknown[];
  endpoint: string;
  page?: number;
  pageSize?: number;
  /** Terme de recherche ; ignoré en dessous de 2 caractères. */
  search?: string;
  /** Nom du paramètre attendu par l'API (`q` ou `search`). */
  searchParam?: string;
  /** Filtres supplémentaires (`status`, `supplier_id`…). */
  filters?: Record<string, string | number | boolean | null | undefined>;
  sort?: string | null;
  order?: "asc" | "desc";
  enabled?: boolean;
}) {
  const filterSignature = JSON.stringify(filters ?? {});

  return useQuery({
    queryKey: [
      ...queryKey,
      "page",
      page,
      pageSize,
      search ?? "",
      sort ?? "",
      order,
      filterSignature,
    ],
    queryFn: async (): Promise<PagedList<T>> => {
      const params: Record<string, string | number | boolean> = {
        skip: (page - 1) * pageSize,
        limit: pageSize,
      };
      if (search && search.trim().length >= 2) params[searchParam] = search.trim();
      for (const [key, value] of Object.entries(filters ?? {})) {
        if (value === undefined || value === null || value === "") continue;
        params[key] = value;
      }
      if (sort) {
        params.sort = sort;
        params.order = order;
      }
      const res = await apiClient.get(endpoint, { params });
      const items = res.data as T[];
      const raw = Number(res.headers["x-total-count"]);
      return { items, total: Number.isFinite(raw) ? raw : items.length };
    },
    enabled,
    // La page précédente reste affichée pendant le chargement de la suivante.
    placeholderData: keepPreviousData,
  });
}
