/** Lecture et écriture d'un paramètre simple (`/core/settings/{clé}`). */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

export function useSetting<T>(key: string) {
  return useQuery({
    queryKey: ["settings", key],
    queryFn: async (): Promise<T> => (await apiClient.get(`/core/settings/${key}`)).data.value,
  });
}

/** Tous les paramètres affichés sont relus : l'un peut en changer un autre. */
export function useSaveSetting(key: string, type: "integer" | "json") {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (value: unknown) => {
      await apiClient.put(`/core/settings/${key}`, { value, type, is_public: true });
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["settings"] }),
  });
}
