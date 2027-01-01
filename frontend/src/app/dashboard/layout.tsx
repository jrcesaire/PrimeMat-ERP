/**
 * Layout du dashboard — sidebar + header + contenu.
 *
 * Client component : gère l'état réduit/étendu de la sidebar
 * (persisté en localStorage).
 *
 * La sidebar n'est montée que sur le tableau de bord : dès qu'on entre dans un
 * module (toute autre page `/dashboard/...`), elle est totalement retirée du
 * DOM et le module occupe toute la largeur. La navigation entre modules passe
 * alors par le bouton « Retour » (écran précédent) et le raccourci lanceur
 * « Toutes les applications » du header.
 */
"use client";

import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";
import { MobileNav } from "@/components/layout/mobile-nav";
import { FormScreenProvider } from "@/components/ui/form-screen";
import { BrumeRail } from "@/components/layout/brume-rail";
import {
  BRUME_COLUMN,
  BRUME_FRAME,
  BRUME_PANEL,
  BrumeHeader,
} from "@/components/layout/brume-shell";
import {
  ATELIER_COLUMN,
  ATELIER_FRAME,
  ATELIER_PANEL,
  AtelierHeader,
} from "@/components/layout/atelier-header";
import { useDisplay } from "@/components/providers/theme-provider";
import { subscribePosFocus } from "@/lib/pos-focus";

const SIDEBAR_KEY = "erp-sidebar-collapsed";
/** Page d'accueil du dashboard — seule page où la sidebar reste affichée. */
const DASHBOARD_HOME = "/dashboard";
/**
 * Préfixe des Paramètres : tout l'écran (rail + sections) occupe la largeur
 * disponible, sans le plafond de 1212 px réservé aux écrans de module.
 */
const SETTINGS_PREFIX = "/dashboard/settings";
/** Éditeur de devis et de commande : le tableau des articles veut la place. */
const QUOTE_EDITOR = "/dashboard/sales/quotes/new";

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const { display } = useDisplay();
  const [collapsed, setCollapsed] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  // Mode focus caisse : la page POS masque sidebar + header pendant la vente.
  const [posFocus, setPosFocus] = useState(false);

  // Hors tableau de bord, on est dans un module : la sidebar est retirée
  // (le slash final éventuel est ignoré).
  const route = (pathname ?? "").replace(/\/+$/, "") || "/";
  const showSidebar = !posFocus && route === DASHBOARD_HOME;
  // Les Paramètres s'étendent sur toute la largeur de l'écran : leur rail et
  // leurs tableaux n'ont pas de largeur naturelle à respecter. Le tableau de
  // bord aussi : sa colonne de droite (livraisons prévues) a besoin de place.
  const fullWidth =
    route === DASHBOARD_HOME ||
    route === QUOTE_EDITOR ||
    route === SETTINGS_PREFIX ||
    route.startsWith(`${SETTINGS_PREFIX}/`);

  useEffect(() => {
    try {
      setCollapsed(localStorage.getItem(SIDEBAR_KEY) === "1");
    } catch {
      // localStorage indisponible — garde la sidebar étendue
    }
  }, []);

  useEffect(() => subscribePosFocus(setPosFocus), []);

  const toggleSidebar = () => {
    setCollapsed((prev) => {
      try {
        localStorage.setItem(SIDEBAR_KEY, prev ? "0" : "1");
      } catch {
        // ignore
      }
      return !prev;
    });
  };

  // « Brume » et « Atelier » : même contenu, autre cadre. En mode focus caisse,
  // tous les affichages laissent l'écran entier à la vente.
  //
  // Les affichages partagent VOLONTAIREMENT la même arborescence (seuls
  // les classes, le menu et l'en-tête changent) : React conserve ainsi la page
  // en place pendant la bascule. Avec des `return` distincts, elle serait
  // recréée et une saisie en cours (devis, facture…) serait perdue.
  const brume = display === "brume" && !posFocus;
  const atelier = display === "atelier" && !posFocus;
  const framed = brume || atelier;

  return (
    <div
      className={
        brume ? BRUME_FRAME : atelier ? ATELIER_FRAME : "flex h-screen bg-subtle"
      }
    >
      {brume ? (
        <BrumeRail orientation="vertical" />
      ) : (
        !atelier &&
        showSidebar && (
          <div className="hidden lg:flex">
            <Sidebar collapsed={collapsed} />
          </div>
        )
      )}
      <MobileNav open={drawerOpen} onOpenChange={setDrawerOpen} />
      <div
        className={
          brume
            ? BRUME_COLUMN
            : atelier
              ? ATELIER_COLUMN
              : "flex min-w-0 flex-1 flex-col overflow-hidden"
        }
      >
        {brume && <BrumeHeader />}
        {atelier && <AtelierHeader />}
        {!framed && !posFocus && (
          <Header
            showBackButton
            showSidebarToggle={showSidebar}
            sidebarCollapsed={collapsed}
            onToggleSidebar={toggleSidebar}
            onOpenMenu={() => setDrawerOpen(true)}
          />
        )}
        {/* Zone défilante : atteignable au clavier même sans contrôle à l'écran. */}
        <main
          tabIndex={0}
          className={
            brume
              ? BRUME_PANEL
              : atelier
                ? ATELIER_PANEL
                : posFocus
                  ? "app-main min-h-0 flex-1 overflow-hidden"
                  : "app-main flex-1 overflow-y-auto focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary bg-canvas px-4 py-6 lg:px-5"
          }
        >
          {/* Un seul conteneur, présent aussi en mode focus caisse : si `children`
              changeait de place dans l'arbre, React recréerait la page au passage
              en plein écran et la caisse perdrait la vente demandée, le produit
              scanné ou la vente suspendue qu'on vient de reprendre.

              Hors focus : largeur de la maquette (1212 px), qui remplace l'ancien
              rembourrage fixe `px-[150px]` — illisible sur petit écran. Les
              Paramètres en sont exemptés : plein écran, ils profitent aux
              grilles, tableaux et listes de modules. */}
          <div
            className={
              posFocus
                ? "h-full"
                : fullWidth || framed
                  ? "w-full"
                  : "mx-auto w-full max-w-[1212px]"
            }
          >
            <FormScreenProvider enabled={!posFocus}>{children}</FormScreenProvider>
          </div>
        </main>
      </div>
      {framed && <BrumeRail orientation="horizontal" />}
    </div>
  );
}
