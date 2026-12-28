/**
 * Header du dashboard — bouton retour à l'écran précédent, utilisateur et menu.
 *
 * Le bouton retour est le premier élément en haut à gauche : il ramène à
 * l'écran précédent (`router.back()`). Quand il n'y a aucun écran précédent
 * dans l'application (accès direct par lien partagé ou nouvel onglet), il se
 * replie sur le lanceur d'applications.
 */
"use client";

import { useEffect, useMemo, useRef } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useCurrentUser, useLogout } from "@/hooks/useAuth";
import { AGENCY_SWITCH_PATH } from "@/lib/agency-selection";
import { Button } from "@/components/ui/button";
import { backClosesScreen } from "@/components/ui/form-screen";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { User, LogOut, Menu, Settings, Bell, ArrowLeft, LayoutGrid, PanelLeftClose, PanelLeftOpen, Store } from "lucide-react";
import { canLeave } from "@/lib/leave-guard";
import { currentLocation } from "@/lib/nav-config";
import { GlobalSearch } from "@/components/layout/global-search";
import { ThemeSelector } from "@/components/dashboard/ThemeSelector";
import { ThemeToggle } from "@/components/dashboard/ThemeToggle";
import { useCurrentCompany, useCurrentAgency } from "@/hooks/useAuth";

/** Écran de repli quand il n'y a aucun écran précédent dans l'application. */
const FALLBACK_ROUTE = "/";

export function Header({
  title = "Tableau de bord",
  showBackButton = false,
  showSidebarToggle = false,
  sidebarCollapsed = false,
  showCompany = true,
  onToggleSidebar,
  onOpenMenu,
}: {
  title?: string;
  showBackButton?: boolean;
  showSidebarToggle?: boolean;
  sidebarCollapsed?: boolean;
  /** Affiche le nom de l'entreprise, son établissement et la pastille de site. */
  showCompany?: boolean;
  onToggleSidebar?: () => void;
  /** Ouvre le menu en tiroir (écrans étroits). */
  onOpenMenu?: () => void;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const { data: user } = useCurrentUser();
  const { data: company } = useCurrentCompany();
  // Établissement actif (porté par le jeton) : c'est lui qui identifie le site
  // sur lequel l'utilisateur travaille, pas le champ libre de l'entreprise.
  const { agency, canSwitch } = useCurrentAgency();
  const logoutMutation = useLogout();

  // Fil d'Ariane et titre de l'onglet, déduits de `nav-config`.
  const location = useMemo(() => currentLocation(pathname, title), [pathname, title]);
  useEffect(() => {
    const parts = [location.page, location.module, company?.name ?? "GEA ERP"];
    document.title = parts.filter(Boolean).join(" · ");
  }, [location, company?.name]);

  /** Nom affiché dans le menu du compte. */
  const userName =
    user?.full_name ||
    [user?.first_name, user?.last_name].filter(Boolean).join(" ") ||
    user?.email ||
    "Utilisateur";

  // Navigations effectuées DANS l'application depuis l'affichage de ce header.
  // Distingue un vrai « écran précédent » d'un accès direct (lien partagé,
  // nouvel onglet) derrière lequel il n'y a rien à retrouver.
  const inAppDepth = useRef(0);
  const previousPathname = useRef<string | null>(null);

  useEffect(() => {
    if (
      previousPathname.current !== null &&
      previousPathname.current !== pathname
    ) {
      inAppDepth.current += 1;
    }
    previousPathname.current = pathname;
  }, [pathname]);

  const handleLogout = async () => {
    await logoutMutation.mutateAsync();
  };

  /** Quitte la page, après accord si une saisie n'est pas enregistrée. */
  const leave = async (navigate: () => void) => {
    if (await canLeave()) navigate();
  };

  /** Retour à l'écran précédent — repli sur le lanceur si aucun historique. */
  const handleBack = () => {
    // Un formulaire ouvert à la place de la page : « Retour » le referme.
    if (backClosesScreen()) return window.history.back();
    void leave(goBack);
  };
  const goBack = () => {
    if (inAppDepth.current === 0) {
      router.push(FALLBACK_ROUTE);
      return;
    }
    router.back();
  };

  return (
    <header className="flex h-20 shrink-0 items-center gap-4 border-b border-line bg-surface px-4 sm:px-6">
      {/* Gauche : bascules, identité de l'entreprise et fil d'Ariane */}
      <div className="flex min-w-0 items-center gap-3">
        {onOpenMenu && (
          <Button
            variant="ghost"
            size="icon"
            className="lg:hidden"
            onClick={onOpenMenu}
            title="Ouvrir le menu"
            aria-label="Ouvrir le menu"
          >
            <Menu className="h-5 w-5" />
          </Button>
        )}
        {showSidebarToggle && (
          <Button
            variant="ghost"
            size="icon"
            className="hidden lg:inline-flex"
            onClick={onToggleSidebar}
            title={sidebarCollapsed ? "Afficher le menu latéral" : "Réduire le menu latéral"}
            aria-label={sidebarCollapsed ? "Afficher le menu latéral" : "Réduire le menu latéral"}
          >
            {sidebarCollapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <PanelLeftClose className="h-4 w-4" />
            )}
          </Button>
        )}
        {showBackButton && (
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={handleBack}
              title="Retour à l'écran précédent"
              aria-label="Retour à l'écran précédent"
            >
              <ArrowLeft className="h-4 w-4" />
              <span className="hidden sm:inline">Retour</span>
            </Button>
            <Button
              variant="ghost"
              size="icon"
              onClick={() => void leave(() => router.push("/"))}
              title="Toutes les applications"
              aria-label="Toutes les applications"
            >
              <LayoutGrid className="h-4 w-4" />
            </Button>
          </>
        )}

        {showCompany && (
          <>
            <div className="hidden min-w-0 md:block">
              <p className="truncate text-body font-semibold leading-tight text-ink">
                {company?.name ?? "Entreprise"}
              </p>
              <p className="truncate text-tiny leading-tight text-muted">
                {agency?.name ?? company?.establishment ?? "Espace entreprise"}
              </p>
            </div>

            <span className="hidden text-body text-faint md:inline">/</span>
          </>
        )}
        <p className="truncate text-body text-ink">
          {location.module && (
            <span className="hidden text-muted sm:inline">{location.module} / </span>
          )}
          <span className="font-semibold">{location.page}</span>
        </p>
      </div>

      {/* Centre : recherche globale (⌘ K) */}
      <div className="mx-auto hidden w-full max-w-[312px] lg:block">
        <GlobalSearch />
      </div>

      {/* Droite : thème, notifications, compte et site actif */}
      <div className="flex shrink-0 items-center gap-2">
        <ThemeToggle />
        <Button
          variant="ghost"
          size="icon"
          aria-label="Notifications"
          title="Notifications"
        >
          <Bell className="h-4 w-4" />
        </Button>

        <div className="mx-1 hidden h-8 w-px bg-line sm:block" />

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              variant="ghost"
              className="h-auto flex-col items-start gap-0 px-2 py-1 text-left"
            >
              <span className="text-body font-semibold leading-tight text-ink">
                {userName}
              </span>
              <span className="text-tiny leading-tight text-muted">
                {user?.is_superuser ? "Superadministrateur" : "Utilisateur"}
              </span>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            <DropdownMenuLabel>Mon compte</DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={() => void leave(() => router.push("/dashboard/settings"))}>
              <User className="mr-2 h-4 w-4" />
              Profil
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => void leave(() => router.push("/dashboard/settings"))}>
              <Settings className="mr-2 h-4 w-4" />
              Paramètres
            </DropdownMenuItem>
            {/* Changement de site : réservé aux comptes multi-établissements. */}
            {canSwitch && (
              <DropdownMenuItem onClick={() => void leave(() => router.push(AGENCY_SWITCH_PATH))}>
                <Store className="mr-2 h-4 w-4" />
                Changer d&apos;établissement
              </DropdownMenuItem>
            )}
            <DropdownMenuSeparator />
            {/* La palette de couleurs est réglée depuis le menu du compte. */}
            <div className="px-2 py-1.5">
              <ThemeSelector />
            </div>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={handleLogout}>
              <LogOut className="mr-2 h-4 w-4" />
              Déconnexion
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>

        {showCompany && (
          <div className="hidden items-center gap-2 rounded-control bg-primary-soft px-3 py-1.5 lg:flex">
            <Store className="h-4 w-4 text-primary" />
            <span className="max-w-[140px] truncate text-small font-medium text-primary">
              {agency?.name ?? company?.establishment ?? company?.name ?? "Site"}
            </span>
          </div>
        )}
      </div>
    </header>
  );
}
