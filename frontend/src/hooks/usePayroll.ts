/**
 * Hooks du module Paie — employés, contrats, périodes/lots, bulletins,
 * paramètres (taux) et déclarations CNPS / ITS.
 */
"use client";

import {
  type QueryClient,
  useQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { fetchAll } from "@/lib/api/fetch-all";
import {
  CmuDeclaration,
  CnpsDeclaration,
  DascDeclaration,
  DgiDeclaration,
  DisaDeclaration,
  FdfpDeclaration,
  ItsDeclaration,
  ItsRegularization,
  PayrollEmployee,
  PayrollEmployeeCreate,
  PayrollEmployeeDeletionRequest,
  PayrollEmployeeUpdate,
  PayrollCompliance,
  PayrollDeclarationSnapshot,
  PayrollDeclarationStatus,
  PayrollPayslip,
  PayrollPeriod,
  PayrollRun,
  PayrollSettings,
  PayrollStructure,
  State301Declaration,
} from "@/lib/types";

export const PAYROLL_KEYS = {
  employees: "payroll-employees",
  structures: "payroll-structures",
  periods: "payroll-periods",
  payslips: "payroll-payslips",
  settings: "payroll-settings",
  cnps: "payroll-cnps",
  its: "payroll-its",
  cmu: "payroll-cmu",
  fdfp: "payroll-fdfp",
  dgi: "payroll-dgi",
  disa: "payroll-disa",
  dasc: "payroll-dasc",
  state301: "payroll-state301",
  itsRegularization: "payroll-its-regularization",
  compliance: "payroll-compliance",
  declarationStatus: "payroll-declaration-status",
  declarationSnapshot: "payroll-declaration-snapshot",
};

/** Un lot ou un bulletin modifié change aussi la période, l'alerte et l'état. */
function invalidatePayroll(queryClient: QueryClient) {
  for (const key of [
    PAYROLL_KEYS.payslips,
    PAYROLL_KEYS.periods,
    PAYROLL_KEYS.compliance,
  ]) {
    queryClient.invalidateQueries({ queryKey: [key] });
  }
}

// --- Employés ------------------------------------------------------- #
export function useEmployees(search?: string) {
  return useQuery({
    queryKey: [PAYROLL_KEYS.employees, search ?? ""],
    queryFn: () => fetchAll<PayrollEmployee>("/payroll/employees", { search }),
  });
}

/**
 * Salariés paginés (lot L1) : total dans `X-Total-Count`, recherche et tri
 * délégués au serveur. `useEmployees()` reste utilisée par les écrans qui
 * veulent toute la liste (sélecteurs de contrats, lots de paie).
 */
export function useEmployeesPage({
  page = 1,
  pageSize = 20,
  search,
  sort,
  order = "asc",
  enabled = true,
}: {
  page?: number;
  pageSize?: number;
  search?: string;
  sort?: string | null;
  order?: "asc" | "desc";
  enabled?: boolean;
} = {}) {
  return useQuery({
    queryKey: [
      PAYROLL_KEYS.employees,
      "page",
      page,
      pageSize,
      search ?? "",
      sort ?? "",
      order,
    ],
    queryFn: async (): Promise<{ items: PayrollEmployee[]; total: number }> => {
      const params: Record<string, string | number> = {
        skip: (page - 1) * pageSize,
        limit: pageSize,
      };
      if (search && search.trim().length >= 2) params.search = search.trim();
      if (sort) {
        params.sort = sort;
        params.order = order;
      }
      const res = await apiClient.get("/payroll/employees", { params });
      const items = res.data as PayrollEmployee[];
      const raw = Number(res.headers["x-total-count"]);
      return { items, total: Number.isFinite(raw) ? raw : items.length };
    },
    enabled,
  });
}

export function useCreateEmployee() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: PayrollEmployeeCreate): Promise<PayrollEmployee> => {
      const res = await apiClient.post("/payroll/employees", data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.employees] });
    },
  });
}

export function useDeleteEmployee() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number): Promise<void> => {
      await apiClient.delete(`/payroll/employees/${id}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.employees] });
    },
  });
}

export function useUpdateEmployee() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      data,
    }: {
      id: number;
      data: PayrollEmployeeUpdate;
    }): Promise<PayrollEmployee> => {
      const res = await apiClient.put(`/payroll/employees/${id}`, data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.employees] });
    },
  });
}

export function useArchiveEmployee() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number): Promise<PayrollEmployee> => {
      const res = await apiClient.post(`/payroll/employees/${id}/archive`);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.employees] });
    },
  });
}

export function useRestoreEmployee() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number): Promise<PayrollEmployee> => {
      const res = await apiClient.post(`/payroll/employees/${id}/restore`);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.employees] });
    },
  });
}

export function useRequestEmployeeDeletion() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      reason,
    }: {
      id: number;
      reason?: string;
    }): Promise<PayrollEmployeeDeletionRequest> => {
      const res = await apiClient.post(`/payroll/employees/${id}/deletion-requests`, {
        reason,
      });
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.employees] });
    },
  });
}

export function useApproveEmployeeDeletion() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (requestId: number): Promise<PayrollEmployeeDeletionRequest> => {
      const res = await apiClient.post(
        `/payroll/employees/deletion-requests/${requestId}/approve`,
      );
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.employees] });
    },
  });
}

export function useRejectEmployeeDeletion() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      requestId,
      reason,
    }: {
      requestId: number;
      reason?: string;
    }): Promise<PayrollEmployeeDeletionRequest> => {
      const res = await apiClient.post(
        `/payroll/employees/deletion-requests/${requestId}/reject`,
        { reason },
      );
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.employees] });
    },
  });
}

export function useCancelEmployeeDeletion() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (requestId: number): Promise<PayrollEmployeeDeletionRequest> => {
      const res = await apiClient.post(
        `/payroll/employees/deletion-requests/${requestId}/cancel`,
      );
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.employees] });
    },
  });
}

// --- Structures ----------------------------------------------------- #
export function usePayrollStructures() {
  return useQuery({
    queryKey: [PAYROLL_KEYS.structures],
    queryFn: async (): Promise<PayrollStructure[]> => {
      const res = await apiClient.get("/payroll/structures");
      return res.data;
    },
  });
}

// --- Périodes & lots ------------------------------------------------ #
export function usePayrollPeriods() {
  return useQuery({
    queryKey: [PAYROLL_KEYS.periods],
    queryFn: async (): Promise<PayrollPeriod[]> => {
      const res = await apiClient.get("/payroll/periods");
      return res.data;
    },
  });
}

export function useCreatePeriod() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: {
      name: string;
      date_start: string;
      date_end: string;
      payment_date?: string | null;
    }): Promise<PayrollPeriod> => {
      const res = await apiClient.post("/payroll/periods", data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.periods] });
    },
  });
}

export function useGenerateRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (periodId: number): Promise<PayrollRun> => {
      const res = await apiClient.post(`/payroll/periods/${periodId}/runs`);
      return res.data;
    },
    onSuccess: () => {
      invalidatePayroll(queryClient);
    },
  });
}

export function useValidateRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (runId: number): Promise<PayrollRun> => {
      const res = await apiClient.post(`/payroll/runs/${runId}/validate`);
      return res.data;
    },
    onSuccess: () => {
      invalidatePayroll(queryClient);
    },
  });
}

export function usePayRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      runId,
      treasury,
      paymentDate,
    }: {
      runId: number;
      treasury: "bank" | "cash" | "mobile_money";
      paymentDate?: string;
    }): Promise<PayrollRun> => {
      const res = await apiClient.post(`/payroll/runs/${runId}/pay`, null, {
        params: { treasury, payment_date: paymentDate || undefined },
      });
      return res.data;
    },
    onSuccess: () => {
      invalidatePayroll(queryClient);
    },
  });
}

// --- Bulletins ------------------------------------------------------ #
export function usePayslips(periodId?: number | null) {
  return useQuery({
    queryKey: [PAYROLL_KEYS.payslips, periodId ?? null],
    queryFn: () =>
      fetchAll<PayrollPayslip>("/payroll/payslips", { run_id: periodId }),
  });
}

/**
 * Bulletins paginés (lot L1) : total dans `X-Total-Count`, tri serveur.
 * Sans tri explicite, le serveur renvoie les plus récents d'abord.
 */
export function usePayslipsPage({
  page = 1,
  pageSize = 20,
  runId,
  sort,
  order = "desc",
  enabled = true,
}: {
  page?: number;
  pageSize?: number;
  runId?: number | null;
  sort?: string | null;
  order?: "asc" | "desc";
  enabled?: boolean;
} = {}) {
  return useQuery({
    queryKey: [
      PAYROLL_KEYS.payslips,
      "page",
      page,
      pageSize,
      runId ?? null,
      sort ?? "",
      order,
    ],
    queryFn: async (): Promise<{ items: PayrollPayslip[]; total: number }> => {
      const params: Record<string, string | number> = {
        skip: (page - 1) * pageSize,
        limit: pageSize,
      };
      if (runId) params.run_id = runId;
      if (sort) {
        params.sort = sort;
        params.order = order;
      }
      const res = await apiClient.get("/payroll/payslips", { params });
      const items = res.data as PayrollPayslip[];
      const raw = Number(res.headers["x-total-count"]);
      return { items, total: Number.isFinite(raw) ? raw : items.length };
    },
    enabled,
  });
}

export function useComputePayslip() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number): Promise<PayrollPayslip> => {
      const res = await apiClient.post(`/payroll/payslips/${id}/compute`);
      return res.data;
    },
    onSuccess: () => {
      invalidatePayroll(queryClient);
    },
  });
}

export function useValidatePayslip() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number): Promise<PayrollPayslip> => {
      const res = await apiClient.post(`/payroll/payslips/${id}/validate`);
      return res.data;
    },
    onSuccess: () => {
      invalidatePayroll(queryClient);
    },
  });
}

export function useAddPayslipInput() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (args: {
      id: number;
      input_code: string;
      name: string;
      amount: number;
    }): Promise<PayrollPayslip> => {
      const { id, ...body } = args;
      const res = await apiClient.post(`/payroll/payslips/${id}/inputs`, body);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.payslips] });
    },
  });
}

// --- Paramètres de paie (taux) -------------------------------------- #
export function usePayrollSettings() {
  return useQuery({
    queryKey: [PAYROLL_KEYS.settings],
    queryFn: async (): Promise<PayrollSettings> => {
      const res = await apiClient.get("/payroll/settings");
      return res.data;
    },
  });
}

export function useUpdatePayrollSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: Partial<PayrollSettings>): Promise<PayrollSettings> => {
      const res = await apiClient.put("/payroll/settings", data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.settings] });
    },
  });
}

export function useApplyPayrollSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (): Promise<{ status: string }> => {
      const res = await apiClient.post("/payroll/settings/apply");
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.settings] });
    },
  });
}

// --- Déclarations --------------------------------------------------- #
export function useCnpsDeclaration(periodId: number | null) {
  return useQuery({
    queryKey: [PAYROLL_KEYS.cnps, periodId],
    enabled: !!periodId,
    queryFn: async (): Promise<CnpsDeclaration> => {
      const res = await apiClient.get("/payroll/declarations/cnps", {
        params: { period_id: periodId },
      });
      return res.data;
    },
  });
}

export function useItsDeclaration(periodId: number | null) {
  return useQuery({
    queryKey: [PAYROLL_KEYS.its, periodId],
    enabled: !!periodId,
    queryFn: async (): Promise<ItsDeclaration> => {
      const res = await apiClient.get("/payroll/declarations/its", {
        params: { period_id: periodId },
      });
      return res.data;
    },
  });
}


export function useCmuDeclaration(periodId: number | null) {
  return useQuery({
    queryKey: [PAYROLL_KEYS.cmu, periodId],
    enabled: !!periodId,
    queryFn: async (): Promise<CmuDeclaration> => {
      const res = await apiClient.get("/payroll/declarations/cmu", {
        params: { period_id: periodId },
      });
      return res.data;
    },
  });
}

export function useFdfpDeclaration(periodId: number | null) {
  return useQuery({
    queryKey: [PAYROLL_KEYS.fdfp, periodId],
    enabled: !!periodId,
    queryFn: async (): Promise<FdfpDeclaration> => {
      const res = await apiClient.get("/payroll/declarations/fdfp", {
        params: { period_id: periodId },
      });
      return res.data;
    },
  });
}

export function useDgiDeclaration(periodId: number | null) {
  return useQuery({
    queryKey: [PAYROLL_KEYS.dgi, periodId],
    enabled: !!periodId,
    queryFn: async (): Promise<DgiDeclaration> => {
      const res = await apiClient.get("/payroll/declarations/dgi", {
        params: { period_id: periodId },
      });
      return res.data;
    },
  });
}


export function useDisaDeclaration(year: number) {
  return useQuery({
    queryKey: [PAYROLL_KEYS.disa, year],
    queryFn: async (): Promise<DisaDeclaration> => {
      const res = await apiClient.get("/payroll/declarations/annual/disa", {
        params: { year },
      });
      return res.data;
    },
  });
}

export function useDascDeclaration(year: number) {
  return useQuery({
    queryKey: [PAYROLL_KEYS.dasc, year],
    queryFn: async (): Promise<DascDeclaration> => {
      const res = await apiClient.get("/payroll/declarations/annual/dasc", {
        params: { year },
      });
      return res.data;
    },
  });
}

export function useState301Declaration(year: number) {
  return useQuery({
    queryKey: [PAYROLL_KEYS.state301, year],
    queryFn: async (): Promise<State301Declaration> => {
      const res = await apiClient.get("/payroll/declarations/annual/state-301", {
        params: { year },
      });
      return res.data;
    },
  });
}

export function useItsRegularization(year: number) {
  return useQuery({
    queryKey: [PAYROLL_KEYS.itsRegularization, year],
    queryFn: async (): Promise<ItsRegularization> => {
      const res = await apiClient.get(
        "/payroll/declarations/annual/its-regularization",
        { params: { year } },
      );
      return res.data;
    },
  });
}


export function usePayrollCompliance() {
  return useQuery({
    queryKey: [PAYROLL_KEYS.compliance],
    queryFn: async (): Promise<PayrollCompliance> => {
      const res = await apiClient.get("/payroll/declarations/compliance");
      return res.data;
    },
  });
}


export function useDeclarationStatus(
  declarationType: "cnps" | "its" | "cmu" | "fdfp" | "dgi",
  periodId: number | null,
) {
  return useQuery({
    queryKey: [PAYROLL_KEYS.declarationStatus, declarationType, periodId],
    enabled: periodId != null,
    queryFn: async (): Promise<PayrollDeclarationStatus> => {
      const res = await apiClient.get(
        `/payroll/declarations/${declarationType}/status`,
        { params: { period_id: periodId } },
      );
      return res.data;
    },
  });
}

export function useDeclarationSnapshot(
  declarationType: "cnps" | "its" | "cmu" | "fdfp" | "dgi",
  periodId: number | null,
) {
  return useQuery({
    queryKey: [PAYROLL_KEYS.declarationSnapshot, declarationType, periodId],
    enabled: periodId != null,
    queryFn: async (): Promise<PayrollDeclarationSnapshot> => {
      const res = await apiClient.get(
        `/payroll/declarations/${declarationType}/snapshot`,
        { params: { period_id: periodId } },
      );
      return res.data;
    },
  });
}


export function useUpdateDeclarationStatus() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      declarationType: "cnps" | "its" | "cmu" | "fdfp" | "dgi";
      periodId: number;
      status: "generated" | "filed" | "paid";
      reference?: string;
      notes?: string;
    }): Promise<PayrollDeclarationStatus> => {
      const res = await apiClient.post(
        `/payroll/declarations/${payload.declarationType}/status`,
        {
          status: payload.status,
          reference: payload.reference,
          notes: payload.notes,
        },
        { params: { period_id: payload.periodId } },
      );
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.declarationStatus] });
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.declarationSnapshot] });
      queryClient.invalidateQueries({ queryKey: [PAYROLL_KEYS.compliance] });
    },
  });
}

