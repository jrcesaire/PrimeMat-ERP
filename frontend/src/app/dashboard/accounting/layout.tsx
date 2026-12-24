/**
 * Layout du module Comptabilité — rubriques groupées à gauche, contenu à droite.
 *
 * Douze pastilles et une rangée d'onglets précédaient le titre de chaque page :
 * trop de choix d'un coup, et rien qui dise où l'on est. Les mêmes entrées sont
 * ici rangées par usage dans une colonne, et le titre ouvre la page. Sur écran
 * étroit, la colonne devient une liste déroulante groupée.
 *
 * Les entrées viennent de `lib/nav-config` et suivent les mêmes permissions que
 * la barre latérale ; seul leur regroupement est décrit ici.
 */
"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

import { useCurrentUser, usePermission } from "@/hooks/useAuth";
import { accountingRubrics } from "@/lib/accounting-rubrics";
import { cn } from "@/lib/utils";

export default function AccountingLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { data: currentUser } = useCurrentUser();
  const can = usePermission();
  // Profil non chargé : aucun filtrage (évite un clignotement au premier rendu).
  const rubrics = accountingRubrics(
    (permission) => !permission || !currentUser || can(permission),
  );

  const path = (pathname ?? "").replace(/\/+$/, "");
  // La racine du module ouvre la balance.
  const route =
    path === "/dashboard/accounting" ? "/dashboard/accounting/balance" : path;
  const isActive = (href: string) =>
    route === href || route.startsWith(`${href}/`);
  const activeHref =
    rubrics.flatMap((rubric) => rubric.items).find((item) => isActive(item.href))
      ?.href ?? "";

  return (
    <div className="flex flex-col gap-6 lg:flex-row">
      <div className="lg:hidden">
        <label
          htmlFor="accounting-rubric"
          className="mb-1 block text-small font-medium text-muted"
        >
          Rubrique
        </label>
        <select
          id="accounting-rubric"
          value={activeHref}
          onChange={(event) => router.push(event.target.value)}
          className="h-10 w-full rounded-control border border-line bg-surface px-3 text-body text-ink"
        >
          {activeHref === "" && <option value="">— Choisir —</option>}
          {rubrics.map((rubric) => (
            <optgroup key={rubric.label} label={rubric.label}>
              {rubric.items.map((item) => (
                <option key={item.href} value={item.href}>
                  {item.label}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
      </div>

      <nav
        aria-label="Rubriques de la comptabilité"
        className="hidden w-48 shrink-0 space-y-5 lg:block"
      >
        {rubrics.map((rubric) => (
          <div key={rubric.label}>
            <p className="mb-1 px-3 text-small font-semibold text-muted">
              {rubric.label}
            </p>
            {rubric.items.map((item) => {
              const active = item.href === activeHref;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "block rounded-control px-3 py-1.5 text-body transition-colors",
                    active
                      ? "bg-primary-soft font-semibold text-primary"
                      : "text-ink hover:bg-subtle",
                  )}
                >
                  {item.label}
                </Link>
              );
            })}
          </div>
        ))}
      </nav>

      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}
