/** Hooks des postes relais — /core/relay. */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { RelayConflict, RelayPost, RelayRules, RelayStatus } from "@/lib/relay";
import type { Agency } from "@/lib/types";

const BASE = "/core/relay";
const POSTS = ["relay", "posts"];
const CONFLICTS = ["relay", "conflicts"];
const STATUS = ["relay", "status"];

/** État de ce poste ; sur un serveur, une seule question puis plus rien. */
export function useRelayStatus() {
  return useQuery({
    queryKey: STATUS,
    queryFn: async (): Promise<RelayStatus> => (await apiClient.get(`${BASE}/local/status`)).data,
    staleTime: Infinity,
    refetchInterval: (query) => (query.state.data?.relay ? 10_000 : false),
    retry: false,
  });
}

export function useRelaySync() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => apiClient.post(`${BASE}/local/sync`),
    // Le passage se fait en tâche de fond : l'état est relu peu après.
    onSuccess: () => {
      setTimeout(() => queryClient.invalidateQueries({ queryKey: STATUS }), 2_000);
    },
  });
}

export function useRelayPair() {
  return useMutation({
    mutationFn: async (data: { server_url: string; code: string }) =>
      (await apiClient.post(`${BASE}/local/pair`, data)).data as {
        agency_name: string;
        relay_name: string;
      },
  });
}

export function useRelayPosts(enabled: boolean) {
  return useQuery({
    queryKey: POSTS,
    queryFn: async (): Promise<{ posts: RelayPost[]; rules: RelayRules }> =>
      (await apiClient.get(`${BASE}/posts`)).data,
    enabled,
    refetchInterval: 30_000,
  });
}

/** Toutes les succursales de l'entreprise, même sans affectation du compte. */
export function useRelayAgencies() {
  return useQuery({
    queryKey: ["settings", "agencies"],
    queryFn: async (): Promise<Agency[]> => (await apiClient.get("/core/agencies/")).data,
    select: (agencies) => agencies.filter((agency) => !agency.is_archived),
  });
}

export function useRelayConflicts(enabled: boolean) {
  return useQuery({
    queryKey: CONFLICTS,
    queryFn: async (): Promise<RelayConflict[]> => (await apiClient.get(`${BASE}/conflicts`)).data,
    enabled,
  });
}

function useRelayAction<T, R>(action: (input: T) => Promise<R>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: action,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["relay"] }),
  });
}

export const useCreateRelay = () =>
  useRelayAction(
    async (data: { name: string; agency_id: number }) =>
      (await apiClient.post(`${BASE}/posts`, data)).data as RelayPost & { code: string },
  );

export const useRelayCode = () =>
  useRelayAction(
    async (id: number) => (await apiClient.post(`${BASE}/posts/${id}/code`)).data as { code: string },
  );

export const useRevokeRelay = () =>
  useRelayAction(async (id: number) => apiClient.post(`${BASE}/posts/${id}/revoke`));

export const useResolveConflict = () =>
  useRelayAction(async (id: number) => apiClient.post(`${BASE}/conflicts/${id}/resolve`));
