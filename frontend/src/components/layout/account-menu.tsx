/**
 * Menu du compte — profil, paramètres, établissement, affichage, déconnexion.
 *
 * Partagé par les en-têtes de tous les affichages : une entrée ajoutée ici
 * apparaît donc partout.
 */
"use client";

import { useRouter } from "next/navigation";
import { LogOut, Settings, Store, User } from "lucide-react";

import { DisplaySelector } from "@/components/dashboard/DisplaySelector";
import { ThemeSelector } from "@/components/dashboard/ThemeSelector";
import { useDisplay } from "@/components/providers/theme-provider";
import {
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown-menu";
import { useCurrentAgency, useLogout } from "@/hooks/useAuth";
import { AGENCY_SWITCH_PATH } from "@/lib/agency-selection";

export function AccountMenuContent() {
  const router = useRouter();
  const { canSwitch } = useCurrentAgency();
  const { display } = useDisplay();
  const logoutMutation = useLogout();

  return (
    <DropdownMenuContent align="end" className="w-56">
      <DropdownMenuLabel>Mon compte</DropdownMenuLabel>
      <DropdownMenuSeparator />
      <DropdownMenuItem onClick={() => router.push("/dashboard/settings")}>
        <User className="mr-2 h-4 w-4" />
        Profil
      </DropdownMenuItem>
      <DropdownMenuItem onClick={() => router.push("/dashboard/settings")}>
        <Settings className="mr-2 h-4 w-4" />
        Paramètres
      </DropdownMenuItem>
      {/* Changement de site : réservé aux comptes multi-établissements. */}
      {canSwitch && (
        <DropdownMenuItem onClick={() => router.push(AGENCY_SWITCH_PATH)}>
          <Store className="mr-2 h-4 w-4" />
          Changer d&apos;établissement
        </DropdownMenuItem>
      )}
      <DropdownMenuSeparator />
      {/* La palette de couleurs est réglée depuis le menu du compte. */}
      <div className="px-2 py-1.5">
        <DisplaySelector />
        {/* Les autres affichages ont leurs propres teintes. */}
        {display === "classic" && (
          <div className="mt-2">
            <ThemeSelector />
          </div>
        )}
      </div>
      <DropdownMenuSeparator />
      <DropdownMenuItem onClick={() => logoutMutation.mutateAsync()}>
        <LogOut className="mr-2 h-4 w-4" />
        Déconnexion
      </DropdownMenuItem>
    </DropdownMenuContent>
  );
}
