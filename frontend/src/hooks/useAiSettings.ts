/**
 * Hooks de Paramètres › Assistant IA.
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { AiApiFormat } from "@/lib/ai-providers";

const KEY = ["ai-settings"];

export interface AiSettingsInput {
  api_format: AiApiFormat;
  base_url: string;
  /** Masquée en lecture ; renvoyée telle quelle, elle reste inchangée. */
  api_key: string;
  model: string;
  timeout_seconds: number;
}

export interface AiSettings extends AiSettingsInput {
  configured: boolean;
  local: boolean;
}

export interface AiTestResult {
  ok: boolean;
  message: string;
  models: string[];
}

export function useAiSettings() {
  return useQuery({
    queryKey: KEY,
    queryFn: async (): Promise<AiSettings> => (await apiClient.get("/ai/settings")).data,
  });
}

export function useSaveAiSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (input: AiSettingsInput): Promise<AiSettings> =>
      (await apiClient.put("/ai/settings", input)).data,
    onSuccess: (data) => {
      queryClient.setQueryData(KEY, data);
      queryClient.invalidateQueries({ queryKey: ["ai-status"] });
    },
  });
}

/** Essaie les réglages saisis sans les enregistrer (un modèle local peut être lent). */
export function useTestAiSettings() {
  return useMutation({
    mutationFn: async (input: AiSettingsInput): Promise<AiTestResult> =>
      (await apiClient.post("/ai/settings/test", input, { timeout: 280_000 })).data,
  });
}
