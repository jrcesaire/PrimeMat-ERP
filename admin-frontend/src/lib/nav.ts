/**
 * Navigation de la console — source unique de vérité.
 *
 * Cinq entrées, pas six : la console n'a qu'un sujet (les accès et leur
 * périmètre). Toute entrée supplémentaire devrait être justifiée par une
 * fonction d'administration, pas par une envie de symétrie avec l'ERP.
 *
 * `permission` reprend le code exact exigé par l'API. Afficher une entrée que le
 * serveur refuse (`403`) serait un mensonge d'interface.
 */
import {
  Building2,
  LayoutDashboard,
  Package,
  ScrollText,
  ShieldCheck,
  Users,
  type LucideIcon,
} from "lucide-react";

export interface ConsoleNavItem {
  /** Identifiant stable, utilisé pour l'état actif et les tests. */
  key: string;
  label: string;
  href: string;
  icon: LucideIcon;
  /** Permission métier exigée par l'API pour cette section. */
  permission?: string;
  /** Phrase d'infobulle — jamais affichée sous un chiffre. */
  description: string;
}

export const CONSOLE_HOME = "/console";

export const CONSOLE_NAV: ConsoleNavItem[] = [
  {
    key: "accueil",
    label: "Vue d'ensemble",
    href: CONSOLE_HOME,
    icon: LayoutDashboard,
    description: "Comptes, établissements et anomalies à traiter",
  },
  {
    key: "utilisateurs",
    label: "Utilisateurs",
    href: "/console/utilisateurs",
    icon: Users,
    permission: "user:view",
    description: "Créer, suspendre, révoquer, affecter aux rôles et aux sites",
  },
  {
    key: "roles",
    label: "Rôles",
    href: "/console/roles",
    icon: ShieldCheck,
    permission: "role:view",
    description: "Composer les droits par module, dupliquer un rôle système",
  },
  {
    key: "etablissements",
    label: "Établissements",
    href: "/console/etablissements",
    icon: Building2,
    permission: "agency:view",
    description: "Succursales, siège, archivage et affectations",
  },
  {
    key: "catalogue",
    label: "Catalogue par site",
    href: "/console/catalogue",
    icon: Package,
    permission: "product:view",
    description: "Activer ou désactiver un produit pour un établissement",
  },
  {
    key: "audit",
    label: "Journal",
    href: "/console/audit",
    icon: ScrollText,
    permission: "audit_log:view",
    description: "Qui a changé quoi, quand et depuis quelle adresse",
  },
];

/**
 * Entrée active d'après l'URL.
 *
 * Le premier segment après `/console` suffit : `/console/utilisateurs/12` et
 * `/console/utilisateurs` allument la même entrée. La racine `/console` allume
 * « Vue d'ensemble » — c'est un cas particulier, car sinon toutes les
 * sous-pages l'allumeraient.
 */
export function activeNavKey(pathname: string | null | undefined): string {
  const parts = (pathname ?? "").split("/").filter(Boolean);
  const section = parts[1] ?? "";
  if (!section) return "accueil";
  return CONSOLE_NAV.some((item) => item.key === section) ? section : "accueil";
}

/** Entrées visibles pour un profil ; le superutilisateur voit tout. */
export function visibleNav(
  isAllowed: (permission?: string) => boolean,
): ConsoleNavItem[] {
  return CONSOLE_NAV.filter((item) => isAllowed(item.permission));
}
