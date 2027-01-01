/**
 * Dépenses et catégories de dépenses.
 */
"use client";

import { useEffect, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";
import { fetchAll } from "@/lib/api/fetch-all";
import type {
  EntryLine,
  Expense,
  ExpenseCategory,
  ExpenseEntry,
  ExpenseOptions,
  ExpensePayload,
} from "@/lib/expenses";

const LIST = "expenses";
const CATEGORIES = "expense-categories";
const OPTIONS = "expense-options";
const URL_PATH = "/finance/expenses";
const CATEGORIES_PATH = "/finance/expense-categories";

export function useExpenses() {
  return useQuery({ queryKey: [LIST], queryFn: () => fetchAll<Expense>(URL_PATH) });
}

export function useExpense(id: number) {
  return useQuery({
    queryKey: [LIST, id],
    queryFn: async (): Promise<Expense> => (await apiClient.get(`${URL_PATH}/${id}`)).data,
    enabled: !!id,
  });
}

export function useExpenseEntries(id: number) {
  return useQuery({
    queryKey: [LIST, id, "entries"],
    queryFn: async (): Promise<ExpenseEntry[]> =>
      (await apiClient.get(`${URL_PATH}/${id}/entries`)).data,
    enabled: !!id,
  });
}

export function useExpenseOptions(enabled = true) {
  return useQuery({
    queryKey: [OPTIONS],
    queryFn: async (): Promise<ExpenseOptions> => (await apiClient.get(`${URL_PATH}/options`)).data,
    enabled,
  });
}

export interface ExpensePreview {
  journal_code: string;
  lines: EntryLine[];
  needs_approval: boolean;
}

/** Écriture que produirait la saisie, relue peu après la dernière frappe. */
export function useExpensePreview(payload: ExpensePayload | null) {
  const key = payload ? JSON.stringify(payload) : "";
  const [settled, setSettled] = useState(key);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(key), 350);
    return () => clearTimeout(timer);
  }, [key]);
  const query = useQuery({
    queryKey: ["expense-preview", settled],
    queryFn: async (): Promise<ExpensePreview> =>
      (await apiClient.post(`${URL_PATH}/preview`, JSON.parse(settled))).data,
    enabled: !!settled,
    placeholderData: keepPreviousData,
    gcTime: 0,
    retry: false,
  });
  return { ...query, stale: key !== settled || query.isPlaceholderData };
}

const FILE_REQUEST = {
  headers: { "Content-Type": "multipart/form-data" },
  // Une photo de reçu de plusieurs Mo peut être longue à envoyer.
  timeout: 120_000,
};

export type ExpenseAction =
  | { type: "approve" | "unsettle" | "detach" }
  | { type: "cancel"; reason: string }
  | {
      type: "settle";
      data: { payment_method: string; treasury_account_id: number | null; paid_on: string };
    }
  | { type: "attach"; file: File };

async function runAction(id: number, action: ExpenseAction): Promise<Expense> {
  const url = `${URL_PATH}/${id}`;
  switch (action.type) {
    case "approve":
      return (await apiClient.post(`${url}/approve`)).data;
    case "cancel":
      return (await apiClient.post(`${url}/cancel`, { reason: action.reason || null })).data;
    case "settle":
      return (await apiClient.post(`${url}/settle`, action.data)).data;
    case "unsettle":
      return (await apiClient.delete(`${url}/settle`)).data;
    case "detach":
      return (await apiClient.delete(`${url}/attachment`)).data;
    case "attach": {
      const form = new FormData();
      form.append("file", action.file);
      return (await apiClient.post(`${url}/attachment`, form, FILE_REQUEST)).data;
    }
  }
}

function useRefresh() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all(
      [LIST, CATEGORIES].map((key) => queryClient.invalidateQueries({ queryKey: [key] })),
    );
}

export function useExpenseAction(id: number) {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (action: ExpenseAction) => runAction(id, action),
    onSettled: refresh,
  });
}

/**
 * Enregistre la dépense, puis son justificatif. Un envoi de fichier raté ne
 * remet pas la dépense en cause : elle existe, et `fileError` le signale.
 */
export function useSaveExpense() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async ({
      id,
      data,
      file,
    }: {
      id?: number;
      data: ExpensePayload;
      file: File | null;
    }): Promise<{ expense: Expense; fileError: unknown }> => {
      const expense: Expense = id
        ? (await apiClient.put(`${URL_PATH}/${id}`, data)).data
        : (await apiClient.post(URL_PATH, data)).data;
      if (!file) return { expense, fileError: null };
      try {
        return { expense: await runAction(expense.id, { type: "attach", file }), fileError: null };
      } catch (fileError) {
        return { expense, fileError: fileError ?? new Error() };
      }
    },
    onSuccess: refresh,
  });
}

/** Ouvre le justificatif dans un nouvel onglet. */
export async function openAttachment(id: number): Promise<void> {
  // Ouvert pendant le clic : après l'attente, le navigateur le bloquerait.
  const tab = window.open("", "_blank");
  try {
    const res = await apiClient.get(`${URL_PATH}/${id}/attachment`, { responseType: "blob" });
    const url = URL.createObjectURL(res.data);
    if (tab) tab.location.href = url;
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  } catch (error) {
    tab?.close();
    throw error;
  }
}

// --- Catégories ---
export function useExpenseCategories() {
  return useQuery({
    queryKey: [CATEGORIES],
    queryFn: async (): Promise<ExpenseCategory[]> => (await apiClient.get(CATEGORIES_PATH)).data,
  });
}

export function useChargeAccounts(enabled: boolean) {
  return useQuery({
    queryKey: [CATEGORIES, "accounts"],
    queryFn: async (): Promise<{ code: string; name: string }[]> =>
      (await apiClient.get(`${CATEGORIES_PATH}/accounts`)).data,
    enabled,
    staleTime: 5 * 60_000,
  });
}

export type CategoryInput = Pick<
  ExpenseCategory,
  "name" | "group_name" | "account_code" | "is_active"
>;

export function useCategoryActions() {
  const refresh = useRefresh();
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: ({ id, data }: { id?: number; data: CategoryInput }) =>
      id
        ? apiClient.put(`${CATEGORIES_PATH}/${id}`, data)
        : apiClient.post(CATEGORIES_PATH, data),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: number) => apiClient.delete(`${CATEGORIES_PATH}/${id}`),
    onSuccess: refresh,
  });
  const setApproval = useMutation({
    mutationFn: (approval_threshold: number) =>
      apiClient.put(`${URL_PATH}/options`, { approval_threshold }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [OPTIONS] }),
  });
  return { save, remove, setApproval };
}
