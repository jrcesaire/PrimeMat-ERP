/**
 * Hooks d'authentification et de garde de la console.
 *
 * Le parcours est celui déjà spécifié pour l'ERP (`docs/multitenant/03-AFD.md`) :
 * connexion → éventuel choix d'établissement → écran d'accueil. S'y ajoute la
 * **garde d'entrée** : sans `admin:view` et sans statut de superutilisateur, la
 * console se referme — le serveur refusant déjà (403), l'interface ne fait que
 * ne pas mentir.
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { apiClient } from "@/lib/api/client";
import { clearTokens, isAuthenticated, setTokens } from "@/lib/auth/auth";
import type { AgencySummary, CurrentUser, LoginRequest, Token } from "@/lib/types";

export const QUERY_KEYS = {
  user: "admin-current-user",
  agencies: "admin-agencies",
  overview: "admin-overview",
  activity: "admin-activity",
  audit: "admin-audit",
  auditActions: "admin-audit-actions",
};

export const AGENCY_SELECTION_PATH = "/select-agency";
export const LOGIN_PATH = "/login";
export const CONSOLE_HOME = "/console";
/** Écran imposé tant que le mot de passe provisoire n'a pas été changé. */
export const PASSWORD_CHANGE_PATH = "/change-password";

/** Permission d'entrée de la console (Q-02). */
export const ADMIN_PERMISSION = "admin:view";

/**
 * Route à ouvrir après une connexion réussie.
 *
 * Fonction pure : elle est testable et évite d'éparpiller la règle dans trois
 * `useEffect`.
 */
export function resolvePostLoginPath(token: Token): string {
  if (token.requires_agency_selection) return AGENCY_SELECTION_PATH;
  return CONSOLE_HOME;
}

/** Un profil a-t-il le droit d'ouvrir la console ? */
export function hasConsoleAccess(user: CurrentUser | null | undefined): boolean {
  if (!user) return false;
  if (user.is_superuser) return true;
  return (user.permissions ?? []).includes(ADMIN_PERMISSION);
}

export function useLogin() {
  const router = useRouter();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (data: LoginRequest): Promise<Token> => {
      const response = await apiClient.post("/core/auth/login", data);
      return response.data;
    },
    onSuccess: (token) => {
      setTokens(token);
      queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.user] });
      router.push(resolvePostLoginPath(token));
    },
  });
}

/** Établissements que le profil courant peut sélectionner. */
export function useAgencies() {
  return useQuery({
    queryKey: [QUERY_KEYS.agencies],
    queryFn: async (): Promise<AgencySummary[]> => {
      if (!isAuthenticated()) return [];
      const response = await apiClient.get("/core/auth/agencies");
      return response.data;
    },
    staleTime: 1000 * 60 * 5,
  });
}

/** Choisit (ou change) l'établissement actif ; le serveur réémet les jetons. */
export function useSelectAgency() {
  const router = useRouter();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (agencyId: number): Promise<Token> => {
      const response = await apiClient.post("/core/auth/select-agency", {
        agency_id: agencyId,
      });
      return response.data;
    },
    onSuccess: (token) => {
      setTokens(token);
      queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.user] });
      queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.agencies] });
      router.push(CONSOLE_HOME);
      router.refresh();
    },
  });
}

/** Profil connecté (`/core/auth/me`). */
export function useCurrentUser() {
  return useQuery({
    queryKey: [QUERY_KEYS.user],
    queryFn: async (): Promise<CurrentUser | null> => {
      if (!isAuthenticated()) return null;
      const response = await apiClient.get("/core/auth/me");
      return response.data;
    },
    staleTime: 1000 * 30,
  });
}

export function useLogout() {
  const router = useRouter();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async () => {
      try {
        await apiClient.post("/core/auth/logout");
      } catch {
        // La déconnexion locale doit aboutir même si l'endpoint échoue.
      }
    },
    onSuccess: () => {
      clearTokens();
      queryClient.clear();
      router.push(LOGIN_PATH);
      router.refresh();
    },
  });
}

/**
 * Changement du mot de passe par l'utilisateur lui-même (Q-14).
 *
 * Le serveur incrémente `token_version`, donc l'ancien jeton meurt : il renvoie
 * un jeton neuf, qu'on installe immédiatement. Sans cela, l'utilisateur serait
 * déconnecté pour avoir fait exactement ce qu'on lui demandait.
 */
export function useChangePassword() {
  const router = useRouter();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (payload: {
      currentPassword: string;
      newPassword: string;
    }): Promise<Token> => {
      const response = await apiClient.post("/core/auth/change-password", {
        current_password: payload.currentPassword,
        new_password: payload.newPassword,
      });
      return response.data;
    },
    onSuccess: (token) => {
      setTokens(token);
      queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.user] });
      queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.agencies] });
      router.push(token.requires_agency_selection ? AGENCY_SELECTION_PATH : CONSOLE_HOME);
      router.refresh();
    },
  });
}

/**
 * Garde de la console.
 *
 * Trois issues : session absente → `/login` ; jeton « en attente de choix » →
 * `/select-agency` ; profil sans `admin:view` → session vidée et retour au
 * formulaire. `ready` n'est vrai que si toutes les conditions sont réunies, ce
 * qui évite d'afficher un écran vide pendant la vérification.
 */
export function useRequireAdmin(): {
  user: CurrentUser | null;
  ready: boolean;
  isLoading: boolean;
  /** Mot de passe provisoire non changé : la console reste fermée. */
  mustChangePassword: boolean;
} {
  const router = useRouter();
  const { data: user, isLoading } = useCurrentUser();

  const authenticated = typeof window !== "undefined" ? isAuthenticated() : false;
  const pendingAgency = Boolean(user?.requires_agency_selection);
  const mustChangePassword = Boolean(user?.must_change_password);
  const allowed = hasConsoleAccess(user);

  useEffect(() => {
    if (isLoading) return;

    if (!authenticated) {
      router.replace(LOGIN_PATH);
      return;
    }
    // Contrainte serveur (`403 password_change_required`) : l'écran de
    // changement passe avant tout le reste, y compris le choix d'établissement.
    if (mustChangePassword) {
      router.replace(PASSWORD_CHANGE_PATH);
      return;
    }
    if (pendingAgency) {
      router.replace(AGENCY_SELECTION_PATH);
      return;
    }
    if (user && !allowed) {
      // Le serveur répondrait 403 : autant ne pas laisser croire le contraire.
      clearTokens();
      router.replace(LOGIN_PATH);
    }
  }, [
    authenticated,
    isLoading,
    mustChangePassword,
    pendingAgency,
    allowed,
    user,
    router,
  ]);

  return {
    user: user ?? null,
    ready:
      !isLoading &&
      authenticated &&
      Boolean(user) &&
      allowed &&
      !pendingAgency &&
      !mustChangePassword,
    isLoading,
    mustChangePassword,
  };
}

/** Vérifie une permission du profil courant (le superutilisateur a tout). */
export function usePermission() {
  const { data: user } = useCurrentUser();
  const permissions = user?.permissions ?? [];
  const isSuper = user?.is_superuser === true;
  return (code?: string): boolean => {
    if (!code) return true;
    return isSuper || permissions.includes(code);
  };
}
