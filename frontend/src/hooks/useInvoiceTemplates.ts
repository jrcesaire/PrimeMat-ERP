/**
 * Modèles de document : liste, modèle utilisé et aperçu imprimé de chacun.
 */
"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";

export interface InvoiceTemplate {
  value: string;
  label: string;
  description?: string;
  /** Dessiné dans l'éditeur : il ne sert qu'aux devis. */
  custom?: boolean;
}

export const TEMPLATES_KEY = ["invoice-templates"];
const SAVED_KEY = ["invoice-template-saved"];

/** À invalider quand le filigrane ou les conditions de vente changent. */
export const TEMPLATE_PREVIEW_KEY = ["invoice-template-preview"];

export function useInvoiceTemplates() {
  return useQuery({
    queryKey: TEMPLATES_KEY,
    queryFn: async (): Promise<{ default: string; templates: InvoiceTemplate[] }> =>
      (await apiClient.get("/core/settings/invoice-templates")).data,
  });
}

/** Clé du modèle enregistré, `null` si rien n'a encore été choisi. */
export function useSavedInvoiceTemplate() {
  return useQuery({
    queryKey: SAVED_KEY,
    queryFn: async (): Promise<string | null> => {
      try {
        const res = await apiClient.get("/core/settings/doc_invoice_template");
        return res.data?.value ?? null;
      } catch (error) {
        // 404 : aucun choix enregistré, le modèle par défaut s'applique.
        if ((error as { response?: { status?: number } }).response?.status === 404) return null;
        throw error;
      }
    },
  });
}

export function useSaveInvoiceTemplate() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (value: string) => {
      await apiClient.put("/core/settings/doc_invoice_template", { value });
      return value;
    },
    onSuccess: (value) => queryClient.setQueryData(SAVED_KEY, value),
  });
}

/**
 * Image d'un devis d'exemple imprimé avec ce modèle. L'API exige le jeton de
 * session : l'image est téléchargée, puis affichée par une adresse locale.
 */
export function useTemplatePreview(template: string | undefined) {
  const { data: blob, isError, isFetching, refetch } = useQuery({
    queryKey: [...TEMPLATE_PREVIEW_KEY, template],
    enabled: Boolean(template),
    queryFn: async (): Promise<Blob> =>
      (
        await apiClient.get(`/core/settings/invoice-templates/${template}/preview`, {
          responseType: "blob",
          // Le premier rendu démarre le moteur d'impression.
          timeout: 90_000,
        })
      ).data,
  });

  const [image, setImage] = useState<{ blob: Blob; url: string } | null>(null);
  useEffect(() => {
    if (!blob) return;
    const url = URL.createObjectURL(blob);
    setImage({ blob, url });
    return () => URL.revokeObjectURL(url);
  }, [blob]);

  return {
    // Jamais l'image du modèle précédent sous le nom du nouveau.
    url: image && image.blob === blob ? image.url : null,
    isError,
    isFetching,
    refetch,
  };
}
