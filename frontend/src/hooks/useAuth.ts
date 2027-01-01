/**
 * Hooks pour l'authentification — utilise react-query.
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { apiClient, handleApiError } from "@/lib/api/client";
import { setTokens, clearTokens, isAuthenticated } from "@/lib/auth/auth";
import { rememberSession } from "@/lib/auth/session";
import {
  AGENCY_SELECTION_PATH,
  resolvePostLoginRoute,
} from "@/lib/agency-selection";
import {
  Agency,
  AgencySummary,
  Company,
  LoginRequest,
  Token,
  UserWithRoles,
} from "@/lib/types";

// Keys pour react-query
export const QUERY_KEYS = {
  user: "user",
  companies: "companies",
  agencies: "agencies",
  modules: "modules",
  permissions: "permissions",
};

export function useLogin() {
  const router = useRouter();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({
      credentials,
    }: {
      credentials: LoginRequest;
      /** « Rester connecté » : faux, la session s'arrête avec le navigateur. */
      remember: boolean;
    }): Promise<Token> => {
      const response = await apiClient.post("/core/auth/login", credentials);
      return response.data;
    },
    onSuccess: async (token, { remember }) => {
      rememberSession(remember);
      setTokens(token);
      queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.user] });

      // Plusieurs établissements : le jeton n'autorise que l'écran de choix.
      if (token.requires_agency_selection) {
        router.push(AGENCY_SELECTION_PATH);
        return;
      }

      // Premier lancement : si l'entreprise n'est pas encore configurée,
      // on redirige vers l'étape 2 du wizard (profil entreprise).
      let needsCompanySetup = false;
      try {
        const res = await apiClient.get("/core/setup/status");
        const status = res.data as {
          needs_company?: boolean;
          company_code?: string | null;
        };
        needsCompanySetup = Boolean(
          status?.needs_company || !status?.company_code,
        );
      } catch {
        // Statut indisponible — comportement normal
      }
      router.push(resolvePostLoginRoute({ needsCompanySetup }));
    },
    onError: (error) => {
      const err = handleApiError(error);
      console.error("Login failed:", err.message);
    },
  });
}

/**
 * Établissements que l'utilisateur courant peut sélectionner.
 *
 * Accessible même avec un jeton « en attente de choix » (route autorisée) :
 * c'est la source de l'écran `/select-agency`.
 */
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

/**
 * Choisit (ou change) l'établissement actif.
 *
 * Le serveur réémet une paire de jetons portant l'établissement : on remplace
 * les jetons locaux puis on **recharge** l'application. Toutes les données en
 * mémoire appartiennent à l'ancien site ; en invalider une partie laissait des
 * ventes ou du stock de l'autre établissement à l'écran.
 */
export function useSelectAgency() {
  return useMutation({
    mutationFn: async (agencyId: number): Promise<Token> => {
      const response = await apiClient.post("/core/auth/select-agency", {
        agency_id: agencyId,
      });
      return response.data;
    },
    onSuccess: (token) => {
      setTokens(token);
      window.location.assign("/");
    },
  });
}

/**
 * Établissement actif et possibilité d'en changer.
 *
 * `canSwitch` reste faux pour un utilisateur mono-affectation : aucune notion
 * de choix ne doit apparaître dans son interface.
 */
export function useCurrentAgency(): {
  agency: Agency | null;
  canSwitch: boolean;
} {
  const { data: user } = useCurrentUser();
  return {
    agency: user?.agency ?? null,
    canSwitch: (user?.agencies?.length ?? 0) > 1,
  };
}

export function useLogout() {
  const router = useRouter();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async () => {
      try {
        await apiClient.post("/core/auth/logout");
      } catch {
        // La deconnexion locale doit aboutir meme si l endpoint echoue
      }
    },
    onSuccess: () => {
      clearTokens();
      queryClient.clear();
      router.push("/login");
      router.refresh();
    },
  });
}

export function useCurrentUser() {
  return useQuery({
    queryKey: [QUERY_KEYS.user],
    queryFn: async (): Promise<UserWithRoles | null> => {
      if (!isAuthenticated()) return null;
      try {
        const response = await apiClient.get("/core/auth/me");
        return response.data;
      } catch (error) {
        if (error instanceof Error && "response" in error) {
          const axiosError = error as { response?: { status: number } };
          if (axiosError.response?.status === 401) {
            clearTokens();
            return null;
          }
        }
        throw error;
      }
    },
    staleTime: 1000 * 60 * 5, // 5 minutes
  });
}

/**
 * Vérifie une permission de l'utilisateur courant (code « ressource:action »).
 *
 * Masque les boutons sensibles (suppression paiement/facture/BL/devis) —
 * la sécurité réelle reste serveur (require_permission → 403).
 */
export function usePermission() {
  const { data: currentUser } = useCurrentUser();
  const permissions = currentUser?.permissions ?? [];
  const isSuper = currentUser?.is_superuser === true;
  return (code: string): boolean => isSuper || permissions.includes(code);
}

/**
 * Entreprise de l'utilisateur courant (logo, nom, coordonnées...).
 * Invalider COMPANY_KEY après une mise à jour (page Paramètres).
 */
export const COMPANY_KEY = ["core", "company"];

export function useCurrentCompany() {
  const { data: user } = useCurrentUser();
  return useQuery({
    queryKey: [...COMPANY_KEY, user?.company_id],
    queryFn: async (): Promise<Company | null> => {
      if (!user?.company_id) return null;
      const response = await apiClient.get(`/core/companies/${user.company_id}`);
      return response.data;
    },
    enabled: !!user?.company_id,
    staleTime: 1000 * 60 * 5,
  });
}

/**
 * Met à jour l'entreprise (identité, logo, référentiel comptable…).
 *
 * L'API expose un PUT : seuls les champs transmis changent. Le cache de
 * l'entreprise est invalidé, ainsi que celui du référentiel comptable, qui en
 * dépend.
 */
export function useUpdateCompany() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      ...data
    }: { id: number } & Partial<Omit<Company, "id">>): Promise<Company> => {
      const response = await apiClient.put(`/core/companies/${id}`, data);
      return response.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: COMPANY_KEY });
    },
  });
}
