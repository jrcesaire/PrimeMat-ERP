/**
 * Hooks du domaine « comptes ».
 *
 * Toute écriture invalide **trois** caches : la liste, la fiche et les
 * indicateurs de l'accueil. Sans la troisième, révoquer un accès laisserait la
 * tuile « comptes suspendus » périmée — visible immédiatement par l'utilisateur.
 */
"use client";

import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";
import type {
  Agency,
  CreateUserPayload,
  PaginatedResponse,
  Role,
  UserAdmin,
  UserAdminCreated,
  UserAdminDetail,
} from "@/lib/types";
import { toApiParams, type UserFilters } from "@/lib/users";

import { QUERY_KEYS } from "./useAuth";

export const USER_KEYS = {
  list: "admin-users",
  detail: "admin-user",
};

export const ROLE_KEYS = { list: "admin-roles" };
export const AGENCY_KEYS = { list: "admin-agencies-list" };

/** Liste filtrée (l'état vient de l'URL, cf. `lib/users.ts`). */
export function useUsersAdmin(filters: UserFilters) {
  return useQuery({
    queryKey: [USER_KEYS.list, filters],
    queryFn: async (): Promise<PaginatedResponse<UserAdmin>> => {
      const response = await apiClient.get("/core/users/", {
        params: toApiParams(filters),
      });
      return response.data;
    },
    // La page précédente reste affichée pendant le chargement de la suivante :
    // sans cela, le tableau clignote à chaque changement de filtre.
    placeholderData: keepPreviousData,
    staleTime: 1000 * 20,
  });
}

export function useUserAdmin(userId: number | null) {
  return useQuery({
    queryKey: [USER_KEYS.detail, userId],
    queryFn: async (): Promise<UserAdminDetail> => {
      const response = await apiClient.get(`/core/users/${userId}`);
      return response.data;
    },
    enabled: userId !== null,
    staleTime: 1000 * 20,
  });
}

/** Rôles attribuables (même entreprise). */
export function useRolesList() {
  return useQuery({
    queryKey: [ROLE_KEYS.list],
    queryFn: async (): Promise<Role[]> => {
      const response = await apiClient.get("/core/roles/");
      return response.data;
    },
    staleTime: 1000 * 60 * 5,
  });
}

/** Établissements du périmètre (archivés exclus côté serveur, cf. filtres). */
export function useAgenciesList() {
  return useQuery({
    queryKey: [AGENCY_KEYS.list],
    queryFn: async (): Promise<Agency[]> => {
      const response = await apiClient.get("/core/agencies/");
      return response.data;
    },
    staleTime: 1000 * 60 * 5,
  });
}

/** Invalide tout ce qu'une écriture sur un compte peut avoir changé. */
function useInvalidateUser(userId?: number) {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: [USER_KEYS.list] });
    void queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.overview] });
    void queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.activity] });
    if (userId !== undefined) {
      void queryClient.invalidateQueries({
        queryKey: [USER_KEYS.detail, userId],
      });
    }
  };
}

export function useCreateUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: CreateUserPayload): Promise<UserAdminCreated> => {
      const response = await apiClient.post("/core/users/", payload);
      return response.data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: [USER_KEYS.list] });
      void queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.overview] });
      void queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.activity] });
    },
  });
}

export function useSetUserRoles(userId: number) {
  const invalidate = useInvalidateUser(userId);
  return useMutation({
    mutationFn: async (roleIds: number[]): Promise<UserAdminDetail> => {
      const response = await apiClient.put(`/core/users/${userId}/roles`, {
        role_ids: roleIds,
      });
      return response.data;
    },
    onSuccess: invalidate,
  });
}

/** Modification de l'identité (nom, prénom, e-mail, téléphone). */
export function useUpdateUserIdentity(userId: number) {
  const invalidate = useInvalidateUser(userId);
  return useMutation({
    mutationFn: async (payload: {
      first_name?: string;
      last_name?: string;
      email?: string;
      phone?: string | null;
      short_code?: string;
    }): Promise<UserAdminDetail> => {
      const response = await apiClient.put(`/core/users/${userId}/identity`, payload);
      return response.data;
    },
    onSuccess: invalidate,
  });
}

export function useSetUserAgencies(userId: number) {
  const invalidate = useInvalidateUser(userId);
  return useMutation({
    mutationFn: async (payload: {
      agency_ids: number[];
      default_agency_id: number | null;
    }): Promise<UserAdminDetail> => {
      const response = await apiClient.put(`/core/users/${userId}/agencies`, payload);
      return response.data;
    },
    onSuccess: invalidate,
  });
}

export function useRevokeUser(userId: number) {
  const invalidate = useInvalidateUser(userId);
  return useMutation({
    mutationFn: async (): Promise<UserAdminDetail> => {
      const response = await apiClient.post(`/core/users/${userId}/revoke`);
      return response.data;
    },
    onSuccess: invalidate,
  });
}

export function useReactivateUser(userId: number) {
  const invalidate = useInvalidateUser(userId);
  return useMutation({
    mutationFn: async (): Promise<UserAdminDetail> => {
      const response = await apiClient.post(`/core/users/${userId}/reactivate`);
      return response.data;
    },
    onSuccess: invalidate,
  });
}

export function useResetUserPassword(userId: number) {
  const invalidate = useInvalidateUser(userId);
  return useMutation({
    mutationFn: async (password?: string): Promise<UserAdminCreated> => {
      const response = await apiClient.post(
        `/core/users/${userId}/reset-password`,
        { password: password ?? null },
      );
      return response.data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteUser() {
  const invalidate = useInvalidateUser();
  return useMutation({
    mutationFn: async (userId: number): Promise<void> => {
      await apiClient.delete(`/core/users/${userId}`);
    },
    onSuccess: invalidate,
  });
}
