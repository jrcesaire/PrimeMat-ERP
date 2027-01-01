/**
 * Menu des modules de l'affichage « Brume ».
 *
 * Contrairement à la sidebar classique, il reste présent sur tous les écrans.
 * Mêmes modules et mêmes permissions (`visibleNavModules`). Ceux qui ne tiennent
 * pas dans la hauteur (ou dans la barre du bas, sur téléphone) passent dans le
 * menu « Plus » : aucun module n'est jamais caché sans accès.
 */
"use client";

import { useLayoutEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { LayoutGrid, MoreHorizontal } from "lucide-react";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useSettingsNav } from "@/components/settings/settings-nav";
import { useCurrentUser, usePermission } from "@/hooks/useAuth";
import { railCapacity, splitModules } from "@/lib/brume-rail";
import { useGuardedPush } from "@/lib/leave-guard";
import { moduleOfRoute, visibleNavModules, type NavItem } from "@/lib/nav-config";
import { cn } from "@/lib/utils";

/** Libellés raccourcis : ils doivent tenir sous une icône. */
const SHORT_LABELS: Record<string, string> = {
  "/dashboard": "Accueil",
  "/dashboard/sales/pos": "Caisse",
  "/dashboard/invoicing": "Factures",
  "/dashboard/accounting": "Compta",
  "/dashboard/settings": "Réglages",
};

const ENTRY =
  "flex h-14 w-full flex-col items-center justify-center gap-1 rounded-control text-small font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rail-ink";
const ENTRY_ACTIVE = "bg-surface text-ink";
const ENTRY_IDLE = "text-rail-ink hover:bg-rail-ink/10";

export const moduleLabel = (item: NavItem) => SHORT_LABELS[item.href] ?? item.label;

/** Modules ouverts à l'utilisateur, dans l'ordre du menu. */
export function useVisibleModules(): NavItem[] {
  const settingsNav = useSettingsNav();
  const { data: currentUser } = useCurrentUser();
  const can = usePermission();
  return visibleNavModules(
    // Profil pas encore chargé : aucun filtrage, comme la sidebar classique.
    (permission) => !permission || !currentUser || can(permission),
    settingsNav.map((section) => ({ label: section.label, href: section.href })),
  ).map(({ item }) => item);
}

export function BrumeRail({ orientation }: { orientation: "vertical" | "horizontal" }) {
  const pathname = usePathname();
  const goTo = useGuardedPush();
  const modules = useVisibleModules();
  const railRef = useRef<HTMLElement>(null);
  const [capacity, setCapacity] = useState(orientation === "vertical" ? 12 : 5);

  // Nombre d'entrées qui tiennent dans la hauteur disponible.
  useLayoutEffect(() => {
    const rail = railRef.current;
    if (orientation !== "vertical" || !rail) return;
    const measure = () => setCapacity(railCapacity(rail.clientHeight));
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(rail);
    return () => observer.disconnect();
  }, [orientation]);

  const activeHref = moduleOfRoute(pathname)?.href;

  const { shown, hidden } = splitModules(modules, capacity);

  return (
    <nav
      ref={railRef}
      aria-label="Modules"
      className={cn(
        "shrink-0 gap-2 rounded-card bg-rail p-2",
        orientation === "vertical"
          ? "hidden w-[88px] flex-col overflow-hidden md:flex"
          : "grid grid-cols-5 md:hidden",
      )}
    >
      {shown.map((item) => (
        <Link
          key={item.href}
          href={item.href}
          title={item.label}
          aria-current={item.href === activeHref ? "page" : undefined}
          className={cn(ENTRY, item.href === activeHref ? ENTRY_ACTIVE : ENTRY_IDLE)}
        >
          <item.icon className="h-5 w-5 shrink-0" aria-hidden="true" />
          <span className="max-w-full truncate">{moduleLabel(item)}</span>
        </Link>
      ))}

      <DropdownMenu>
        <DropdownMenuTrigger
          className={cn(
            ENTRY,
            hidden.some((item) => item.href === activeHref)
              ? ENTRY_ACTIVE
              : ENTRY_IDLE,
          )}
        >
          <MoreHorizontal className="h-5 w-5 shrink-0" aria-hidden="true" />
          <span>Plus</span>
        </DropdownMenuTrigger>
        <DropdownMenuContent
          side={orientation === "vertical" ? "right" : "top"}
          align="end"
          sideOffset={8}
          className="max-h-[calc(100vh-2rem)] overflow-y-auto"
        >
          {hidden.map((item) => (
            <DropdownMenuItem
              key={item.href}
              onClick={() => goTo(item.href)}
              className={cn(item.href === activeHref && "font-semibold text-primary")}
            >
              <item.icon className="mr-2 h-4 w-4" aria-hidden="true" />
              {item.label}
            </DropdownMenuItem>
          ))}
          {hidden.length > 0 && <DropdownMenuSeparator />}
          <DropdownMenuItem onClick={() => goTo("/")}>
            <LayoutGrid className="mr-2 h-4 w-4" aria-hidden="true" />
            Toutes les applications
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </nav>
  );
}
