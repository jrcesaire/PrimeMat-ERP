/**
 * En-tête de l'affichage « Atelier ».
 *
 * Trois groupes de pastilles posés sur le fond de page : l'entreprise, les
 * modules, puis les outils et le compte. Il n'y a pas de menu latéral : la page
 * dispose de toute la largeur. Les modules qui ne tiennent pas passent dans
 * « Plus » ; sur téléphone, ils sont dans la barre du bas (`BrumeRail`).
 */
"use client";

import { useLayoutEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowLeft, Bell, ChevronDown, LayoutGrid, Search, X } from "lucide-react";

import { ThemeToggle } from "@/components/dashboard/ThemeToggle";
import { AccountMenuContent } from "@/components/layout/account-menu";
import { BrumeRail, moduleLabel, useVisibleModules } from "@/components/layout/brume-rail";
import { GlobalSearch } from "@/components/layout/global-search";
import { RelayIndicator } from "@/components/relay/relay-indicator";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useAppLocation } from "@/hooks/useAppLocation";
import { useCurrentAgency, useCurrentCompany, useCurrentUser } from "@/hooks/useAuth";
import { useApplyBackground } from "@/hooks/useBackgrounds";
import { useBackNavigation } from "@/hooks/useBackNavigation";
import { navCapacity } from "@/lib/atelier";
import { splitModules } from "@/lib/brume-rail";
import { useGuardedPush } from "@/lib/leave-guard";
import { moduleOfRoute } from "@/lib/nav-config";
import { cn } from "@/lib/utils";

/** Classes du cadre, partagées avec `app/dashboard/layout.tsx`. */
export const ATELIER_FRAME = "atelier-backdrop flex h-screen flex-col";
export const ATELIER_COLUMN = "flex min-h-0 min-w-0 flex-1 flex-col";
export const ATELIER_PANEL =
  "app-main min-h-0 flex-1 overflow-y-auto px-4 py-6 md:px-6 focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary";

const GROUP = "atelier-group flex shrink-0 items-center rounded-full bg-surface p-1";
const ENTRY =
  "flex h-10 shrink-0 items-center gap-1 whitespace-nowrap rounded-full px-4 text-body font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]";
const ENTRY_ACTIVE = "bg-rail text-white";
const ENTRY_IDLE = "text-muted hover:bg-subtle hover:text-ink";

function ModuleNav() {
  const pathname = usePathname();
  const goTo = useGuardedPush();
  const modules = useVisibleModules();
  const zoneRef = useRef<HTMLElement>(null);
  const [width, setWidth] = useState(0);

  // Largeur libre entre l'entreprise et les outils.
  useLayoutEffect(() => {
    const zone = zoneRef.current;
    if (!zone) return;
    const measure = () => setWidth(zone.clientWidth);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(zone);
    return () => observer.disconnect();
  }, []);

  const activeHref = moduleOfRoute(pathname)?.href;
  const { shown, hidden } = splitModules(
    modules,
    navCapacity(modules.map(moduleLabel), width),
  );
  const hiddenActive = hidden.find((item) => item.href === activeHref);

  return (
    <nav
      ref={zoneRef}
      aria-label="Modules"
      className="hidden min-w-0 flex-1 justify-center md:flex"
    >
      <div className={GROUP}>
        {shown.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            title={item.label}
            aria-current={item.href === activeHref ? "page" : undefined}
            className={cn(ENTRY, item.href === activeHref ? ENTRY_ACTIVE : ENTRY_IDLE)}
          >
            {moduleLabel(item)}
          </Link>
        ))}
        <DropdownMenu>
          <DropdownMenuTrigger
            className={cn(ENTRY, hiddenActive ? ENTRY_ACTIVE : ENTRY_IDLE)}
          >
            {/* Le module ouvert reste nommé, même rangé dans « Plus ». */}
            {hiddenActive ? moduleLabel(hiddenActive) : "Plus"}
            <ChevronDown className="h-4 w-4" aria-hidden="true" />
          </DropdownMenuTrigger>
          <DropdownMenuContent
            align="end"
            sideOffset={8}
            className="max-h-[calc(100vh-6rem)] overflow-y-auto"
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
      </div>
    </nav>
  );
}

export function AtelierHeader() {
  const goTo = useGuardedPush();
  const goBack = useBackNavigation();
  useApplyBackground();
  useAppLocation(); // titre de l'onglet du navigateur
  const { data: user } = useCurrentUser();
  const { data: company } = useCurrentCompany();
  const { agency } = useCurrentAgency();
  const [searching, setSearching] = useState(false);

  const companyName = company?.name ?? "GEA ERP";
  const userName =
    user?.full_name ||
    [user?.first_name, user?.last_name].filter(Boolean).join(" ") ||
    user?.email ||
    "Utilisateur";

  return (
    <header className="relative z-20 flex shrink-0 items-center justify-between gap-2 px-4 pt-4 md:gap-4 md:px-6">
      <div className={GROUP}>
        <Button
          variant="ghost"
          size="icon"
          onClick={goBack}
          title="Retour à l'écran précédent"
          aria-label="Retour à l'écran précédent"
        >
          <ArrowLeft className="h-4 w-4" />
        </Button>
        <button
          type="button"
          onClick={() => goTo("/")}
          title="Toutes les applications"
          className="flex h-10 items-center gap-2 rounded-full pr-4 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
        >
          {company?.logo ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={company.logo}
              alt=""
              className="h-8 w-8 shrink-0 object-contain"
            />
          ) : (
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary text-body font-bold text-white">
              {companyName.slice(0, 1).toUpperCase()}
            </span>
          )}
          <span className="sr-only">Toutes les applications</span>
          <span className="block max-w-[104px] truncate text-body font-semibold text-ink sm:max-w-[160px] md:hidden xl:block">
            {agency?.name ?? companyName}
          </span>
        </button>
      </div>

      {searching ? (
        <div className="absolute inset-x-4 top-20 z-30 md:static md:flex md:min-w-0 md:flex-1 md:justify-center">
          <GlobalSearch className="w-full rounded-control bg-surface p-1 md:max-w-[480px]" />
        </div>
      ) : (
        <ModuleNav />
      )}

      <div className={cn(GROUP, "gap-1")}>
        <RelayIndicator />
        <Button
          variant="ghost"
          size="icon"
          onClick={() => setSearching((open) => !open)}
          aria-expanded={searching}
          aria-label={searching ? "Fermer la recherche" : "Rechercher"}
          title={searching ? "Fermer la recherche" : "Rechercher"}
        >
          {searching ? <X className="h-4 w-4" /> : <Search className="h-4 w-4" />}
        </Button>
        <span className="hidden sm:inline-flex">
          <ThemeToggle />
        </span>
        <Button
          variant="ghost"
          size="icon"
          className="hidden sm:inline-flex"
          aria-label="Notifications"
          title="Notifications"
        >
          <Bell className="h-4 w-4" />
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger
            aria-label={`Compte de ${userName}`}
            title={userName}
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-rail text-body font-semibold text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
          >
            {userName.slice(0, 1).toUpperCase()}
          </DropdownMenuTrigger>
          <AccountMenuContent />
        </DropdownMenu>
      </div>
    </header>
  );
}

/** Cadre complet, pour les écrans hors `/dashboard` (lanceur d'applications). */
export function AtelierShell({ children }: { children: React.ReactNode }) {
  return (
    <div className={ATELIER_FRAME}>
      <div className={ATELIER_COLUMN}>
        <AtelierHeader />
        <main className={ATELIER_PANEL}>{children}</main>
      </div>
      <BrumeRail orientation="horizontal" />
    </div>
  );
}
