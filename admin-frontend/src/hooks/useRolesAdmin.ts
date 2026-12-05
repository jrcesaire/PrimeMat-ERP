/**
 * Hooks du domaine « rôles ».
 *
 * Une écriture invalide la liste, la fiche, le catalogue (les compteurs changent)
 * et l'accueil (le nombre de rôles personnalisés y figure).
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";
import type {
  CreateRolePayload,
  PermissionBrief,
  RoleDetail,
  RoleSummary,
} from "@/lib/types";

import { QUERY_KEYS } from "./useAuth";
import { USER_KEYS } from "./useUsersAdmin";

export const ROLE_KEYS = {
  list: "admin-role-list",
  detail: "admin-role-detail",
  catalog: "admin-permission-catalog",
};

/** Rôles de l'entreprise avec leurs compteurs. */
export function useRolesAdmin() {
  return useQuery({
    queryKey: [ROLE_KEYS.list],
    queryFn: async (): Promise<RoleSummary[]> => {
      const response = await apiClient.get("/core/roles/");
      return response.data;
    },
    staleTime: 1000 * 30,
  });
}

/** Catalogue des permissions (chargé une fois par session d'écran). */
export function usePermissionCatalog() {
  return useQuery({
    queryKey: [ROLE_KEYS.catalog],
    queryFn: async (): Promise<PermissionBrief[]> => {
      const response = await apiClient.get("/core/roles/permissions");
      return response.data;
    },
    // Le référentiel ne change qu'au déploiement : inutile de le recharger.
    staleTime: 1000 * 60 * 30,
  });
}

export function useRoleAdmin(roleId: number | null) {
  return useQuery({
    queryKey: [ROLE_KEYS.detail, roleId],
    queryFn: async (): Promise<RoleDetail> => {
      const response = await apiClient.get(`/core/roles/${roleId}`);
      return response.data;
    },
    enabled: roleId !== null,
    staleTime: 1000 * 15,
  });
}

function useInvalidateRoles(roleId?: number) {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: [ROLE_KEYS.list] });
    void queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.overview] });
    void queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.activity] });
    // Les rôles d'un compte changent quand un rôle est supprimé ou modifié.
    void queryClient.invalidateQueries({ queryKey: [USER_KEYS.list] });
    if (roleId !== undefined) {
      void queryClient.invalidateQueries({
        queryKey: [ROLE_KEYS.detail, roleId],
      });
    }
  };
}

export function useCreateRole() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: CreateRolePayload): Promise<RoleDetail> => {
      const response = await apiClient.post("/core/roles/", payload);
      return response.data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: [ROLE_KEYS.list] });
      void queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.overview] });
      void queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.activity] });
    },
  });
}

export function useUpdateRole(roleId: number) {
  const invalidate = useInvalidateRoles(roleId);
  return useMutation({
    mutationFn: async (payload: {
      name?: string;
      description?: string | null;
      is_active?: boolean;
      permission_ids?: number[];
    }): Promise<RoleDetail> => {
      const response = await apiClient.put(`/core/roles/${roleId}`, payload);
      return response.data;
    },
    onSuccess: invalidate,
  });
}

export function useDuplicateRole() {
  const invalidate = useInvalidateRoles();
  return useMutation({
    mutationFn: async (payload: {
      roleId: number;
      name: string;
      code: string;
    }): Promise<RoleDetail> => {
      const response = await apiClient.post(
        `/core/roles/${payload.roleId}/duplicate`,
        { name: payload.name, code: payload.code },
      );
      return response.data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteRole() {
  const invalidate = useInvalidateRoles();
  return useMutation({
    mutationFn: async (roleId: number): Promise<void> => {
      await apiClient.delete(`/core/roles/${roleId}`);
    },
    onSuccess: invalidate,
  });
}
