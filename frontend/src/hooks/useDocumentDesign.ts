/**
 * Éditeur de modèles de devis : lecture, enregistrement, suppression et aperçu
 * d'un modèle en cours de modification.
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { TEMPLATE_PREVIEW_KEY, TEMPLATES_KEY } from "@/hooks/useInvoiceTemplates";
import { apiClient } from "@/lib/api/client";
import type { Design, DesignField, DesignValues } from "@/lib/document-design";

const PATH = "/core/settings/invoice-templates";

export interface TemplateDraft {
  name: string;
  base: string;
  design: Design;
}

/** Jamais repris du cache : l'éditeur part toujours de ce qui est enregistré. */
export function useTemplateDraft(key: string) {
  return useQuery({
    queryKey: ["document-design", key],
    gcTime: 0,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    queryFn: async (): Promise<TemplateDraft> => (await apiClient.get(`${PATH}/${key}`)).data,
  });
}

export function useEditorData() {
  return useQuery({
    queryKey: ["document-design-data"],
    queryFn: async (): Promise<{ fields: DesignField[]; values: DesignValues }> =>
      (await apiClient.get(`${PATH}/editor`)).data,
  });
}

export interface Watermark {
  exists: boolean;
  opacity: number;
  saturation: number;
  preview?: string;
}

export function useWatermark() {
  return useQuery({
    queryKey: ["document-watermark"],
    queryFn: async (): Promise<Watermark> => (await apiClient.get("/core/settings/watermark")).data,
  });
}

function useRefreshTemplates() {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: TEMPLATES_KEY });
    void queryClient.invalidateQueries({ queryKey: TEMPLATE_PREVIEW_KEY });
  };
}

/** Crée le modèle quand `key` est absent. Rend la clé du modèle enregistré. */
export function useSaveDraft() {
  const refresh = useRefreshTemplates();
  return useMutation({
    mutationFn: async ({ key, draft }: { key: string | null; draft: TemplateDraft }) => {
      const res = key
        ? await apiClient.put(`${PATH}/${key}`, draft)
        : await apiClient.post(PATH, draft);
      return res.data.value as string;
    },
    onSuccess: refresh,
  });
}

export function useDeleteTemplate() {
  const refresh = useRefreshTemplates();
  return useMutation({
    mutationFn: async (key: string) => {
      await apiClient.delete(`${PATH}/${key}`);
    },
    onSuccess: refresh,
  });
}

export async function fetchDraftPreview(design: Design, long: boolean): Promise<Blob> {
  const res = await apiClient.post(
    `${PATH}/draft-preview`,
    { design, long },
    { responseType: "blob", timeout: 90_000 },
  );
  return res.data;
}
