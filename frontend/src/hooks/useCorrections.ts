/**
 * Hooks de Paramètres › Corrections (superadministrateur).
 */
"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type {
  AccountingMode,
  CorrectionAction,
  CorrectionRecord,
  CorrectionReport,
  CorrectionTrace,
  CorrectionType,
} from "@/lib/corrections";

const BASE = "/core/corrections";
const KEY = "corrections";

export interface CorrectionBody {
  action: CorrectionAction;
  accounting?: AccountingMode;
  linked?: boolean;
  reason?: string;
  confirmation?: string;
}

export function useCorrectionTypes(enabled: boolean) {
  return useQuery({
    queryKey: [KEY, "types"],
    queryFn: async (): Promise<CorrectionType[]> => (await apiClient.get(`${BASE}/types`)).data,
    enabled,
  });
}

export function useCorrectionLog(enabled: boolean) {
  return useQuery({
    queryKey: [KEY, "log"],
    queryFn: async (): Promise<CorrectionTrace[]> => (await apiClient.get(`${BASE}/log`)).data,
    enabled,
    staleTime: 0,
  });
}

export function useCorrectionRecords(
  kind: string,
  params: { search: string; id?: number; skip: number; limit: number },
  enabled: boolean,
) {
  return useQuery({
    queryKey: [KEY, "records", kind, params],
    queryFn: async (): Promise<{ total: number; items: CorrectionRecord[] }> =>
      (await apiClient.get(`${BASE}/${kind}`, { params })).data,
    enabled,
    staleTime: 0,
    placeholderData: keepPreviousData,
  });
}

/** Conséquences réelles, calculées par le serveur sans rien enregistrer. */
export function useCorrectionPreview(
  kind: string,
  id: number,
  action: CorrectionAction,
  accounting: AccountingMode,
  linked: boolean,
) {
  return useQuery({
    queryKey: [KEY, "preview", kind, id, action, accounting, linked],
    queryFn: async (): Promise<CorrectionReport> =>
      (await apiClient.post(`${BASE}/${kind}/${id}/preview`, { action, accounting, linked })).data,
    staleTime: 0,
    gcTime: 0,
    retry: false,
    refetchOnWindowFocus: false,
  });
}

/** Une correction touche ventes, stock et comptes : tout est relu. */
export function useApplyCorrection(kind: string, id: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: CorrectionBody): Promise<CorrectionReport> =>
      (await apiClient.post(`${BASE}/${kind}/${id}`, body)).data,
    onSuccess: () => void queryClient.invalidateQueries(),
  });
}

export function useEditRecord(kind: string, id: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { values: Record<string, unknown>; reason?: string }) =>
      (await apiClient.patch(`${BASE}/${kind}/${id}`, body)).data,
    onSuccess: () => void queryClient.invalidateQueries(),
  });
}
