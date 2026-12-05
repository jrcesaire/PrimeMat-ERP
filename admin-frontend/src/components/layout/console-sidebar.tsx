/**
 * Barre latérale de la console.
 *
 * Cinq entrées filtrées par permission : une entrée que l'API refuserait n'est
 * jamais affichée. L'état actif suit l'URL, y compris sur les fiches détaillées.
 *
 * Sous 1024 px, la barre se réduit aux **icônes** (56 px au lieu de 232) : sans
 * cela, une fenêtre de 375 px ne laissait que 143 px au contenu et débordait.
 * Chaque lien conserve son nom accessible (`aria-label`) et son infobulle : une
 * barre repliée ne doit pas devenir une barre muette.
 */
"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LogOut } from "lucide-react";

import { useLogout, usePermission } from "@/hooks/useAuth";
import { activeNavKey, visibleNav } from "@/lib/nav";
import { cn } from "@/lib/utils";

import { AdminLockup, AdminSymbol } from "./admin-lockup";

export function ConsoleSidebar() {
  const pathname = usePathname();
  const isAllowed = usePermission();
  const logout = useLogout();

  const items = visibleNav(isAllowed);
  const active = activeNavKey(pathname);

  return (
    <aside className="flex w-14 shrink-0 flex-col border-r border-line bg-surface lg:w-sidebar">
      <div className="flex h-14 items-center justify-center border-b border-line px-2 lg:justify-start lg:px-4">
        <Link
          href="/console"
          aria-label="PrimeMat Console — vue d'ensemble"
          className="rounded-control focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
        >
          <span className="lg:hidden">
            <AdminSymbol className="h-5 w-7" />
          </span>
          <span className="hidden lg:inline-flex">
            <AdminLockup />
          </span>
        </Link>
      </div>

      <nav aria-label="Sections de la console" className="flex-1 overflow-y-auto p-2">
        <ul className="flex flex-col gap-0.5">
          {items.map((item) => {
            const Icon = item.icon;
            const isActive = item.key === active;
            return (
              <li key={item.key}>
                <Link
                  href={item.href}
                  aria-current={isActive ? "page" : undefined}
                  aria-label={item.label}
                  title={item.description}
                  className={cn(
                    "flex items-center justify-center gap-2.5 rounded-control px-2 py-2 text-body transition-colors lg:justify-start lg:px-3",
                    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]",
                    isActive
                      ? "bg-primary-soft font-medium text-primary"
                      : "text-muted hover:bg-subtle hover:text-ink",
                  )}
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span className="hidden truncate lg:inline">{item.label}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="border-t border-line p-2">
        <button
          type="button"
          onClick={() => logout.mutate()}
          disabled={logout.isPending}
          aria-label="Se déconnecter"
          title="Se déconnecter"
          className="flex w-full items-center justify-center gap-2.5 rounded-control px-2 py-2 text-body text-muted transition-colors hover:bg-subtle hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)] disabled:opacity-50 lg:justify-start lg:px-3"
        >
          <LogOut className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span className="hidden truncate lg:inline">Se déconnecter</span>
        </button>
      </div>
    </aside>
  );
}

