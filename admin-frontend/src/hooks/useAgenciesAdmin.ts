/**
 * Hooks du domaine « établissements ».
 *
 * Les mutations invalident **tout** ce qui dépend du périmètre : la liste
 * d'administration, la liste de sélection utilisée par les sélecteurs de comptes,
 * les indicateurs de l'accueil et les affectations des comptes.
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";
import type {
  AgencyAdmin,
  AgencyAdminPayload,
  AgencyMember,
  PaginatedResponse,
  UserAdmin,
} from "@/lib/types";

import { QUERY_KEYS } from "./useAuth";
import { AGENCY_KEYS, USER_KEYS } from "./useUsersAdmin";

export const AGENCY_ADMIN_KEYS = {
  list: "admin-agency-list",
  detail: "admin-agency-detail",
  members: "admin-agency-members",
};

export function useAgenciesAdmin() {
  return useQuery({
    queryKey: [AGENCY_ADMIN_KEYS.list],
    queryFn: async (): Promise<AgencyAdmin[]> => {
      const response = await apiClient.get("/core/agencies/");
      return response.data;
    },
    staleTime: 1000 * 30,
  });
}

export function useAgencyAdmin(agencyId: number | null) {
  return useQuery({
    queryKey: [AGENCY_ADMIN_KEYS.detail, agencyId],
    queryFn: async (): Promise<AgencyAdmin> => {
      const response = await apiClient.get(`/core/agencies/${agencyId}`);
      return response.data;
    },
    enabled: agencyId !== null,
    staleTime: 1000 * 30,
  });
}

/** Comptes affectés à un établissement. */
export function useAgencyMembers(agencyId: number | null) {
  return useQuery({
    queryKey: [AGENCY_ADMIN_KEYS.members, agencyId],
    queryFn: async (): Promise<AgencyMember[]> => {
      const response = await apiClient.get(`/core/agencies/${agencyId}/users`);
      return response.data;
    },
    enabled: agencyId !== null,
    staleTime: 1000 * 20,
  });
}

/** Comptes assignables (une page large suffit pour un sélecteur). */
export function useAssignableUsers() {
  return useQuery({
    queryKey: [USER_KEYS.list, "assignable"],
    queryFn: async (): Promise<UserAdmin[]> => {
      const response = await apiClient.get("/core/users/", {
        params: { limit: 200, sort: "name", order: "asc" },
      });
      const page = response.data as PaginatedResponse<UserAdmin>;
      return page.items;
    },
    staleTime: 1000 * 60,
  });
}

function useInvalidateAgencies(agencyId?: number) {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: [AGENCY_ADMIN_KEYS.list] });
    // Sélecteurs de comptes (autre hook, même endpoint).
    void queryClient.invalidateQueries({ queryKey: [AGENCY_KEYS.list] });
    void queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.overview] });
    void queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.activity] });
    void queryClient.invalidateQueries({ queryKey: [QUERY_KEYS.agencies] });
    void queryClient.invalidateQueries({ queryKey: [USER_KEYS.list] });
    if (agencyId !== undefined) {
      void queryClient.invalidateQueries({
        queryKey: [AGENCY_ADMIN_KEYS.detail, agencyId],
      });
      void queryClient.invalidateQueries({
        queryKey: [AGENCY_ADMIN_KEYS.members, agencyId],
      });
    }
  };
}

export function useCreateAgency() {
  const invalidate = useInvalidateAgencies();
  return useMutation({
    mutationFn: async (payload: AgencyAdminPayload): Promise<AgencyAdmin> => {
      const response = await apiClient.post("/core/agencies/", payload);
      return response.data;
    },
    onSuccess: invalidate,
  });
}

export function useUpdateAgency(agencyId: number) {
  const invalidate = useInvalidateAgencies(agencyId);
  return useMutation({
    mutationFn: async (
      payload: Partial<AgencyAdminPayload>,
    ): Promise<AgencyAdmin> => {
      const response = await apiClient.put(`/core/agencies/${agencyId}`, payload);
      return response.data;
    },
    onSuccess: invalidate,
  });
}

export function useArchiveAgency() {
  const invalidate = useInvalidateAgencies();
  return useMutation({
    mutationFn: async (agencyId: number): Promise<AgencyAdmin> => {
      const response = await apiClient.delete(`/core/agencies/${agencyId}`);
      return response.data;
    },
    onSuccess: invalidate,
  });
}

export function useRestoreAgency() {
  const invalidate = useInvalidateAgencies();
  return useMutation({
    mutationFn: async (agencyId: number): Promise<AgencyAdmin> => {
      const response = await apiClient.post(`/core/agencies/${agencyId}/restore`);
      return response.data;
    },
    onSuccess: invalidate,
  });
}

export function useAssignAgencyMembers(agencyId: number) {
  const invalidate = useInvalidateAgencies(agencyId);
  return useMutation({
    mutationFn: async (userIds: number[]): Promise<AgencyMember[]> => {
      const response = await apiClient.post(`/core/agencies/${agencyId}/users`, {
        user_ids: userIds,
      });
      return response.data;
    },
    onSuccess: invalidate,
  });
}

export function useRemoveAgencyMember(agencyId: number) {
  const invalidate = useInvalidateAgencies(agencyId);
  return useMutation({
    mutationFn: async (userId: number): Promise<void> => {
      await apiClient.delete(`/core/agencies/${agencyId}/users/${userId}`);
    },
    onSuccess: invalidate,
  });
}

/** Délégation « administrateur groupe » / « auditeur groupe » (superadmin). */
export function useSetGroupRole(agencyId: number) {
  const invalidate = useInvalidateAgencies(agencyId);
  return useMutation({
    mutationFn: async (payload: {
      userId: number;
      groupAdmin?: boolean;
      groupAuditor?: boolean;
    }): Promise<AgencyMember> => {
      const response = await apiClient.put(`/core/agencies/${agencyId}/roles`, {
        user_id: payload.userId,
        group_admin: payload.groupAdmin,
        group_auditor: payload.groupAuditor,
      });
      return response.data;
    },
    onSuccess: invalidate,
  });
}
