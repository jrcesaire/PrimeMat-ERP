/**
 * Lecture d'une liste **complète**, page par page.
 *
 * Les listes de l'API sont paginées : sans `limit`, elles s'arrêtent à 100
 * lignes. Les écrans qui ont besoin de tout (sélecteurs, cartes, totaux)
 * perdaient les suivantes sans le signaler.
 *
 * À réserver aux référentiels et aux listes filtrées. Pour parcourir des
 * documents, préférer `usePagedList` : une page à la fois.
 */
import { apiClient } from "./client";

/** Lignes demandées par requête. */
export const FETCH_ALL_PAGE_SIZE = 200;

/** Requêtes menées de front : au-delà, elles se gênent côté serveur. */
const PARALLEL_REQUESTS = 4;

type Params = Record<string, string | number | boolean | null | undefined>;

export async function fetchAll<T>(endpoint: string, params: Params = {}): Promise<T[]> {
  const fetchPage = async (skip: number) => {
    const res = await apiClient.get(endpoint, {
      params: { ...params, skip, limit: FETCH_ALL_PAGE_SIZE },
    });
    const header = res.headers["x-total-count"];
    return {
      items: res.data as T[],
      total: header === undefined ? null : Number(header),
    };
  };

  const first = await fetchPage(0);
  const items = [...first.items];

  // Total connu : une page peut être plus courte que demandé (une fiche
  // commune masquée par sa version locale), seul le total fait foi.
  if (first.total !== null) {
    const offsets: number[] = [];
    for (let skip = FETCH_ALL_PAGE_SIZE; skip < first.total; skip += FETCH_ALL_PAGE_SIZE) {
      offsets.push(skip);
    }
    for (let i = 0; i < offsets.length; i += PARALLEL_REQUESTS) {
      const pages = await Promise.all(
        offsets.slice(i, i + PARALLEL_REQUESTS).map(fetchPage),
      );
      pages.forEach((page) => items.push(...page.items));
    }
    return items;
  }

  // Total inconnu : on continue tant que les pages sont pleines.
  let last = first.items.length;
  for (let skip = FETCH_ALL_PAGE_SIZE; last === FETCH_ALL_PAGE_SIZE; skip += FETCH_ALL_PAGE_SIZE) {
    const page = await fetchPage(skip);
    items.push(...page.items);
    last = page.items.length;
  }
  return items;
}
