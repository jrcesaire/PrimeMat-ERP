/**
 * Barre d'outils de la liste : recherche, filtres, remise à zéro, création.
 *
 * La recherche est **amortie** (300 ms) : sans cela, chaque frappe déclencherait
 * une requête et l'URL changerait à chaque caractère. Les filtres écrivent dans
 * l'URL, jamais dans un état local parallèle.
 */
"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Plus, Search, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { Agency, Role } from "@/lib/types";
import {
  EMPTY_FILTERS,
  buildUserHref,
  hasActiveFilters,
  type StatutFilter,
  type UserFilters,
} from "@/lib/users";

const SEARCH_DELAY_MS = 300;

export function UserFilters({
  filters,
  roles,
  agencies,
}: {
  filters: UserFilters;
  roles: Role[];
  agencies: Agency[];
}) {
  const router = useRouter();
  const [query, setQuery] = useState(filters.q);
  const lastPushed = useRef(filters.q);

  // L'URL fait foi : si elle change (lien partagé, retour arrière), le champ suit.
  useEffect(() => {
    if (filters.q !== lastPushed.current) {
      lastPushed.current = filters.q;
      setQuery(filters.q);
    }
  }, [filters.q]);

  useEffect(() => {
    if (query === lastPushed.current) return;
    const timer = window.setTimeout(() => {
      lastPushed.current = query;
      router.replace(buildUserHref(filters, { q: query }));
    }, SEARCH_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [query, filters, router]);

  const go = (patch: Partial<UserFilters>) => router.replace(buildUserHref(filters, patch));

  const selectClass =
    "h-10 rounded-control border border-line bg-surface px-2.5 text-body text-ink focus:border-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]";

  return (
    <div className="mb-4 flex flex-wrap items-end gap-2">
      <div className="relative min-w-[240px] flex-1">
        <label htmlFor="user-search" className="sr-only">
          Rechercher un compte
        </label>
        <Search
          className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ghost"
          aria-hidden="true"
        />
        <Input
          id="user-search"
          type="search"
          name="q"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Nom, prénom ou e-mail…"
          autoComplete="off"
          spellCheck={false}
          className="pl-9"
        />
      </div>

      <div>
        <label htmlFor="filter-statut" className="sr-only">
          Statut
        </label>
        <select
          id="filter-statut"
          className={selectClass}
          value={filters.statut}
          onChange={(event) =>
            go({ statut: event.target.value as StatutFilter })
          }
        >
          <option value="tous">Tous les statuts</option>
          <option value="actif">Actifs</option>
          <option value="suspendu">Suspendus</option>
        </select>
      </div>

      <div>
        <label htmlFor="filter-role" className="sr-only">
          Rôle
        </label>
        <select
          id="filter-role"
          className={selectClass}
          value={filters.roleId ?? ""}
          onChange={(event) =>
            go({ roleId: event.target.value ? Number(event.target.value) : null })
          }
        >
          <option value="">Tous les rôles</option>
          {roles.map((role) => (
            <option key={role.id} value={role.id}>
              {role.name}
            </option>
          ))}
        </select>
      </div>

      <div>
        <label htmlFor="filter-agence" className="sr-only">
          Établissement
        </label>
        <select
          id="filter-agence"
          className={selectClass}
          value={filters.agencyId ?? ""}
          onChange={(event) =>
            go({
              agencyId: event.target.value ? Number(event.target.value) : null,
            })
          }
        >
          <option value="">Tous les établissements</option>
          {agencies.map((agency) => (
            <option key={agency.id} value={agency.id}>
              {agency.name}
            </option>
          ))}
        </select>
      </div>

      {hasActiveFilters(filters) && (
        <Button
          variant="ghost"
          size="sm"
          onClick={() => router.replace(buildUserHref(EMPTY_FILTERS))}
        >
          <X className="h-4 w-4" aria-hidden="true" />
          Effacer les filtres
        </Button>
      )}

      <Link
        href="/console/utilisateurs/new"
        className="inline-flex h-10 items-center gap-2 rounded-control bg-[var(--btn-primary-bg)] px-4 text-body font-medium text-white transition-colors hover:bg-[var(--btn-primary-hover)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)] focus-visible:ring-offset-1"
      >
        <Plus className="h-4 w-4" aria-hidden="true" />
        Nouveau compte
      </Link>
    </div>
  );
}
