/**
 * Employés — registre du personnel.
 *
 * Le formulaire de création s'ouvre dans une **fenêtre modale** (bouton
 * « Nouveau salarié ») et comporte un libellé pour chaque champ, y compris les
 * paramètres de paie (salaire de base, structure) et la situation familiale
 * (qui détermine les parts fiscales / la RICF).
 */
"use client";

import { useEffect, useState } from "react";
import {
  Archive,
  Pencil,
  Plus,
  RotateCcw,
  ShieldCheck,
  Trash2,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EntityTable, type EntityColumn } from "@/components/ui/entity-table";
import { useConfirm } from "@/components/ui/confirm";
import { RowActions, type RowAction } from "@/components/shared/row-actions";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { PageHeader } from "@/components/ui/page-header";
import { usePermission, useCurrentUser } from "@/hooks/useAuth";
import {
  useApplyPayrollSettings,
  useApproveEmployeeDeletion,
  useArchiveEmployee,
  useCancelEmployeeDeletion,
  useCreateEmployee,
  useEmployeesPage,
  usePayrollStructures,
  useRejectEmployeeDeletion,
  useRequestEmployeeDeletion,
  useRestoreEmployee,
  useUpdateEmployee,
} from "@/hooks/usePayroll";
import { NO_SORT, type SortState } from "@/lib/table";
import type {
  PayrollEmployee,
  PayrollEmployeeCreate,
  PayrollEmployeeUpdate,
} from "@/lib/types";

/** Taille de page de la liste (alignée sur les autres listes). */
const EMPLOYEE_PAGE_SIZE = 20;

function apiDetail(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: string } } })
    ?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

const MARITAL = [
  { value: "single", label: "Célibataire" },
  { value: "married", label: "Marié(e)" },
  { value: "divorced", label: "Divorcé(e)" },
  { value: "widowed", label: "Veuf(ve)" },
];

const inputCls =
  "w-full rounded-control border border-line px-3 py-2 text-body focus:border-line focus:outline-none";
const labelCls = "mb-1 block text-small font-medium text-muted";

const EMPTY_FORM = {
  reference: "",
  first_name: "",
  last_name: "",
  job_title: "",
  marital_status: "single",
  dependents: "",
  cnps_number: "",
  structure_id: "",
  wage: "",
};

const EMPTY_EDIT = {
  reference: "",
  first_name: "",
  last_name: "",
  gender: "unset",
  birth_date: "",
  marital_status: "single",
  dependents: "",
  tax_parts: "",
  job_title: "",
  department: "",
  hire_date: "",
  end_date: "",
  phone: "",
  email: "",
  address: "",
  cnps_number: "",
  tax_id: "",
  id_number: "",
  is_expatriate: false,
  cmu_number: "",
  cmu_spouse_covered: false,
  bank_name: "",
  bank_account: "",
  payment_method: "",
  notes: "",
};

type EditForm = typeof EMPTY_EDIT;

const STATUS_LABEL: Record<string, string> = {
  active: "Actif",
  inactive: "Inactif",
  terminated: "Sorti",
  archived: "Archivé",
  deleted: "Supprimé",
};

const LEVEL_LABEL: Record<string, string> = {
  admin: "Admin",
  manager: "Manager",
  superadmin: "SuperAdmin",
};

function toEditForm(employee: PayrollEmployee): EditForm {
  return {
    reference: employee.reference ?? "",
    first_name: employee.first_name ?? "",
    last_name: employee.last_name ?? "",
    gender: employee.gender ?? "unset",
    birth_date: employee.birth_date ?? "",
    marital_status: employee.marital_status ?? "single",
    dependents:
      employee.dependents === null || employee.dependents === undefined
        ? ""
        : String(employee.dependents),
    tax_parts:
      employee.tax_parts === null || employee.tax_parts === undefined
        ? ""
        : String(employee.tax_parts),
    job_title: employee.job_title ?? "",
    department: employee.department ?? "",
    hire_date: employee.hire_date ?? "",
    end_date: employee.end_date ?? "",
    phone: employee.phone ?? "",
    email: employee.email ?? "",
    address: employee.address ?? "",
    cnps_number: employee.cnps_number ?? "",
    tax_id: employee.tax_id ?? "",
    id_number: employee.id_number ?? "",
    is_expatriate: Boolean(employee.is_expatriate),
    cmu_number: employee.cmu_number ?? "",
    cmu_spouse_covered: Boolean(employee.cmu_spouse_covered),
    bank_name: employee.bank_name ?? "",
    bank_account: employee.bank_account ?? "",
    payment_method: employee.payment_method ?? "",
    notes: employee.notes ?? "",
  };
}

function statusTone(status: string): string {
  if (status === "active") return "bg-success-soft text-success";
  if (status === "archived") return "bg-warning-soft text-warning";
  if (status === "deleted") return "bg-danger-soft text-danger";
  return "bg-subtle text-muted";
}

/** Parts fiscales estimées (barème ivoirien) — miroir de `derive_tax_parts`. */
function estimateParts(marital: string, dependents: string): number {
  const children = Math.max(0, Number(dependents) || 0);
  let base = 1;
  if (marital === "married" || marital === "widowed") base = 2;
  else if (children > 0) base = 1.5;
  return Math.min(base + 0.5 * children, 5);
}

export default function EmployeesPage() {
  const { data: structures = [] } = usePayrollStructures();
  const createEmployee = useCreateEmployee();
  const applySettings = useApplyPayrollSettings();

  // Liste paginée avec recherche et tri serveur (lot L1)
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [sort, setSort] = useState<SortState>(NO_SORT);
  const [page, setPage] = useState(1);

  const { data: employeePage, isLoading: isLoadingEmployees } = useEmployeesPage({
    page,
    pageSize: EMPLOYEE_PAGE_SIZE,
    search: debouncedSearch,
    sort: sort.key,
    order: sort.direction,
  });

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    setPage(1);
  }, [sort.key, sort.direction]);

  const employeeRows = employeePage?.items ?? [];
  const total = employeePage?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / EMPLOYEE_PAGE_SIZE));

  const confirm = useConfirm();
  const can = usePermission();
  const { data: currentUser } = useCurrentUser();
  const canEdit = can("employee:edit");
  const canArchive = can("employee:archive");
  const canDelete = can("employee:delete");
  const canApproveDelete = can("employee:approve_delete");

  const updateEmployee = useUpdateEmployee();
  const archiveEmployee = useArchiveEmployee();
  const restoreEmployee = useRestoreEmployee();
  const requestDeletion = useRequestEmployeeDeletion();
  const approveDeletion = useApproveEmployeeDeletion();
  const rejectDeletion = useRejectEmployeeDeletion();
  const cancelDeletion = useCancelEmployeeDeletion();

  const [editEmployee, setEditEmployee] = useState<PayrollEmployee | null>(null);
  const [editForm, setEditForm] = useState<EditForm>({ ...EMPTY_EDIT });
  const [editError, setEditError] = useState<string | null>(null);
  const [deletionEmployeeId, setDeletionEmployeeId] = useState<number | null>(null);
  const [deletionReason, setDeletionReason] = useState("");
  const [deletionError, setDeletionError] = useState<string | null>(null);

  const deletionEmployee =
    employeeRows.find((employee) => employee.id === deletionEmployeeId) ?? null;
  const deletionRequest = deletionEmployee?.deletion_request ?? null;
  const roleCodes = new Set((currentUser?.roles ?? []).map((role) => role.code));

  /** Miroir client du contrôle serveur : rôle du prochain niveau. */
  const canApproveLevel = (level: string | null): boolean => {
    if (!level || !canApproveDelete) return false;
    if (level === "superadmin") {
      return Boolean(
        currentUser?.is_superuser ||
          roleCodes.has("platform_admin") ||
          roleCodes.has("superadmin") ||
          roleCodes.has("super_admin"),
      );
    }
    if (level === "manager") return roleCodes.has("manager");
    return (
      roleCodes.has("admin") ||
      roleCodes.has("group_admin") ||
      roleCodes.has("administrateur")
    );
  };

  const employeeColumns: EntityColumn<PayrollEmployee>[] = [
    {
      key: "reference",
      header: "Matricule",
      sortable: true,
      render: (employee) => (
        <span className="font-mono text-small text-muted">{employee.reference}</span>
      ),
    },
    {
      key: "last_name",
      header: "Nom",
      sortable: true,
      render: (employee) => (
        <span className="text-body font-medium text-ink">
          {employee.full_name || `${employee.first_name} ${employee.last_name}`}
        </span>
      ),
    },
    {
      key: "job_title",
      header: "Emploi",
      sortable: true,
      render: (employee) => employee.job_title || "—",
    },
    {
      key: "cnps",
      header: "N° CNPS",
      render: (employee) => (
        <span className="font-mono text-small text-muted">{employee.cnps_number || "—"}</span>
      ),
    },
    {
      key: "tax_parts",
      header: "Parts fiscales",
      align: "right",
      render: (employee) => (
        <span className="tabular-nums text-ink">{employee.tax_parts ?? "—"}</span>
      ),
    },
    {
      key: "status",
      header: "Statut",
      sortable: true,
      render: (employee) => (
        <span className="inline-flex flex-wrap items-center gap-1.5">
          <span
            className={`rounded-full px-2 py-0.5 text-tiny font-medium ${statusTone(employee.status)}`}
          >
            {STATUS_LABEL[employee.status] ?? employee.status}
          </span>
          {employee.deletion_request?.status === "pending" && (
            <span className="rounded-full bg-danger-soft px-2 py-0.5 text-tiny font-medium text-danger">
              Suppression en attente
            </span>
          )}
        </span>
      ),
    },
  ];

  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ ...EMPTY_FORM });
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const set = (key: string, value: string) =>
    setForm((prev) => ({ ...prev, [key]: value }));

  const submit = async () => {
    setError(null);
    if (!form.first_name || !form.last_name) {
      setError("Prénom et nom sont obligatoires.");
      return;
    }
    if (!form.structure_id) {
      setError("Choisissez la structure de paie (jeu de règles applicable).");
      return;
    }
    const payload: PayrollEmployeeCreate = {
      // Matricule laissé vide → généré automatiquement (ordre d'entrée,
      // séquence « employee » de Paramètres → Séquences).
      reference: form.reference.trim() || undefined,
      first_name: form.first_name,
      last_name: form.last_name,
      job_title: form.job_title || undefined,
      marital_status: form.marital_status,
      dependents: Number(form.dependents) || 0,
      cnps_number: form.cnps_number || undefined,
      contract: {
        structure_id: Number(form.structure_id),
        wage: Number(form.wage) || 0,
      },
    };
    try {
      await createEmployee.mutateAsync(payload);
      setOpen(false);
      setForm({ ...EMPTY_FORM });
      setNotice(
        `Salarié « ${form.first_name} ${form.last_name} » créé avec son contrat.`,
      );
    } catch (err) {
      setError(apiDetail(err, "Erreur lors de la création du salarié."));
    }
  };

  const initStructure = async () => {
    setError(null);
    try {
      await applySettings.mutateAsync();
      setNotice("Structure de paie « Paie Côte d'Ivoire » créée.");
    } catch (err) {
      setError(apiDetail(err, "Impossible d'initialiser la structure de paie."));
    }
  };

  const openEdit = (employee: PayrollEmployee) => {
    setEditError(null);
    setEditEmployee(employee);
    setEditForm(toEditForm(employee));
  };

  const setEdit = (key: keyof EditForm, value: string | boolean) =>
    setEditForm((prev) => ({ ...prev, [key]: value }));

  const submitEdit = async () => {
    if (!editEmployee) return;
    setEditError(null);
    if (!editForm.first_name.trim() || !editForm.last_name.trim()) {
      setEditError("Prénom et nom sont obligatoires.");
      return;
    }
    const payload: PayrollEmployeeUpdate = {
      reference: editForm.reference.trim() || editEmployee.reference,
      first_name: editForm.first_name.trim(),
      last_name: editForm.last_name.trim(),
      gender: editForm.gender || "unset",
      birth_date: editForm.birth_date || null,
      marital_status: editForm.marital_status || "single",
      dependents: editForm.dependents === "" ? 0 : Number(editForm.dependents),
      tax_parts:
        editForm.tax_parts === "" ? undefined : Number(editForm.tax_parts),
      job_title: editForm.job_title || null,
      department: editForm.department || null,
      hire_date: editForm.hire_date || null,
      end_date: editForm.end_date || null,
      phone: editForm.phone || null,
      email: editForm.email || null,
      address: editForm.address || null,
      cnps_number: editForm.cnps_number || null,
      tax_id: editForm.tax_id || null,
      id_number: editForm.id_number || null,
      is_expatriate: editForm.is_expatriate,
      cmu_number: editForm.cmu_number || null,
      cmu_spouse_covered: editForm.cmu_spouse_covered,
      bank_name: editForm.bank_name || null,
      bank_account: editForm.bank_account || null,
      payment_method: editForm.payment_method || null,
      notes: editForm.notes || null,
    };
    try {
      await updateEmployee.mutateAsync({ id: editEmployee.id, data: payload });
      setNotice(`Fiche de « ${editForm.first_name} ${editForm.last_name} » mise à jour.`);
      setEditEmployee(null);
    } catch (err) {
      setEditError(apiDetail(err, "Erreur lors de la mise à jour du salarié."));
    }
  };
  const handleArchive = async (employee: PayrollEmployee) => {
    const { confirmed } = await confirm({
      title: `Archiver « ${employee.full_name || employee.reference} » ?`,
      description:
        "La fiche reste consultable avec le statut « Archivé ». Les bulletins " +
        "et contrats sont conservés ; aucune suppression définitive n'est faite.",
      confirmLabel: "Archiver",
      cancelLabel: "Annuler",
      tone: "warning",
    });
    if (!confirmed) return;
    try {
      await archiveEmployee.mutateAsync(employee.id);
      setNotice(`Salarié « ${employee.full_name} » archivé.`);
    } catch (err) {
      setError(apiDetail(err, "Archivage impossible."));
    }
  };

  const handleRestore = async (employee: PayrollEmployee) => {
    const { confirmed } = await confirm({
      title: `Rétablir « ${employee.full_name || employee.reference} » ?`,
      description: "La fiche repassera au statut « Actif ».",
      confirmLabel: "Rétablir",
      cancelLabel: "Annuler",
      tone: "warning",
    });
    if (!confirmed) return;
    try {
      await restoreEmployee.mutateAsync(employee.id);
      setNotice(`Salarié « ${employee.full_name} » rétabli.`);
    } catch (err) {
      setError(apiDetail(err, "Rétablissement impossible."));
    }
  };

  const openDeletion = (employee: PayrollEmployee) => {
    setDeletionError(null);
    setDeletionReason("");
    setDeletionEmployeeId(employee.id);
  };

  const submitDeletionRequest = async () => {
    if (!deletionEmployee) return;
    setDeletionError(null);
    try {
      await requestDeletion.mutateAsync({
        id: deletionEmployee.id,
        reason: deletionReason.trim() || undefined,
      });
      setNotice(
        `Demande de suppression de « ${deletionEmployee.full_name} » envoyée : ` +
          "validation Admin → Manager → SuperAdmin requise.",
      );
      setDeletionReason("");
    } catch (err) {
      setDeletionError(apiDetail(err, "Demande de suppression impossible."));
    }
  };

  const approveCurrentStep = async () => {
    if (!deletionRequest) return;
    setDeletionError(null);
    try {
      const updated = await approveDeletion.mutateAsync(deletionRequest.id);
      if (updated.status === "approved") {
        setNotice(
          `Suppression de « ${updated.employee_name} » validée par les trois niveaux.`,
        );
        setDeletionEmployeeId(null);
      } else {
        setNotice(
          `Validation ${LEVEL_LABEL[updated.next_step ?? ""] ?? "enregistrée"} ` +
            "enregistrée. Passez au niveau suivant.",
        );
      }
    } catch (err) {
      setDeletionError(apiDetail(err, "Validation impossible."));
    }
  };

  const rejectCurrentRequest = async () => {
    if (!deletionRequest) return;
    setDeletionError(null);
    try {
      await rejectDeletion.mutateAsync({
        requestId: deletionRequest.id,
        reason: deletionReason.trim() || undefined,
      });
      setNotice(`Demande de suppression de « ${deletionRequest.employee_name} » refusée.`);
      setDeletionReason("");
    } catch (err) {
      setDeletionError(apiDetail(err, "Refus impossible."));
    }
  };

  const cancelCurrentRequest = async () => {
    if (!deletionRequest) return;
    setDeletionError(null);
    try {
      await cancelDeletion.mutateAsync(deletionRequest.id);
      setNotice(`Demande de suppression de « ${deletionRequest.employee_name} » annulée.`);
    } catch (err) {
      setDeletionError(apiDetail(err, "Annulation impossible."));
    }
  };

  const actionsFor = (employee: PayrollEmployee): RowAction[] => {
    const pendingDeletion = employee.deletion_request?.status === "pending";
    return [
      {
        key: "edit",
        label: "Éditer",
        icon: <Pencil className="h-4 w-4" />,
        hidden: !canEdit || employee.status === "deleted" || pendingDeletion,
        onSelect: () => openEdit(employee),
      },
      {
        key: "archive",
        label: "Archiver",
        icon: <Archive className="h-4 w-4" />,
        hidden:
          !canArchive ||
          employee.status === "archived" ||
          employee.status === "deleted" ||
          pendingDeletion,
        onSelect: () => void handleArchive(employee),
      },
      {
        key: "restore",
        label: "Rétablir",
        icon: <RotateCcw className="h-4 w-4" />,
        hidden: !canArchive || employee.status !== "archived",
        onSelect: () => void handleRestore(employee),
      },
      {
        key: "delete",
        label: pendingDeletion
          ? canApproveDelete && !canDelete
            ? "Valider la suppression"
            : "Suivi de la suppression"
          : "Supprimer",
        icon: <Trash2 className="h-4 w-4" />,
        danger: true,
        separatorBefore: true,
        hidden:
          employee.status === "deleted" ||
          (!canDelete && !(canApproveDelete && pendingDeletion)),
        onSelect: () => openDeletion(employee),
      },
    ];
  };


  const parts = estimateParts(form.marital_status, form.dependents);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Employés"
        subtitle="Registre du personnel. Les paramètres de paie sont définis à la création."
        actions={
          <Button onClick={() => { setError(null); setOpen(true); }}>
            <Plus className="mr-2 h-4 w-4" />
            Nouveau salarié
          </Button>
        }
      />

      {notice && (
        <div className="rounded-control bg-success-soft px-4 py-2 text-body text-success">
          {notice}
        </div>
      )}
      {error && !open && (
        <div className="rounded-control bg-danger-soft px-4 py-2 text-body text-danger">{error}</div>
      )}

      {structures.length === 0 && (
        <Card className="border-warning/35 bg-warning-soft p-5">
          <h3 className="text-body font-semibold text-warning">
            Aucune structure de paie
          </h3>
          <p className="mt-1 text-body text-warning">
            Créez la structure par défaut (« Paie Côte d&apos;Ivoire » : barème ITS
            2026, CNPS plafonnée) pour pouvoir enregistrer des salariés.
          </p>
          <Button
            className="mt-3"
            onClick={initStructure}
            disabled={applySettings.isPending}
          >
            {applySettings.isPending ? "Initialisation…" : "Initialiser la structure de paie"}
          </Button>
        </Card>
      )}

      <EntityTable
        columns={employeeColumns}
        rows={employeeRows}
        rowKey={(employee) => employee.id}
        loading={isLoadingEmployees}
        emptyLabel="Aucun salarié enregistré. Cliquez sur « Nouveau salarié »."
        rowActions={(employee) => (
          <RowActions
            label={`Actions pour ${employee.full_name || employee.reference}`}
            actions={actionsFor(employee)}
          />
        )}
        sort={sort}
        onSortChange={setSort}
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Rechercher un nom ou un matricule…"
        page={page}
        pageCount={pageCount}
        total={total}
        onPageChange={setPage}
      />

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>Nouveau salarié</DialogTitle>
            <DialogDescription>
              Identité, situation familiale et paramètres de paie (salaire de base
              et structure de règles).
            </DialogDescription>
          </DialogHeader>

          <div className="grid max-h-[60vh] gap-4 overflow-y-auto pr-1 sm:grid-cols-2">
            <div>
              <label htmlFor="payroll-employees-1" className={labelCls}>Matricule</label>
              <input id="payroll-employees-1" className={inputCls} placeholder="généré automatiquement"
                value={form.reference}
                onChange={(e) => set("reference", e.target.value)} />
              <p className="mt-1 text-tiny text-faint">
                Laisser vide pour une numérotation automatique (MAT-0001,
                MAT-0002…) — réglable dans Paramètres → Séquences.
              </p>
            </div>
            <div>
              <label htmlFor="payroll-employees-2" className={labelCls}>Emploi</label>
              <input id="payroll-employees-2" className={inputCls} placeholder="ex. Chef d'équipe"
                value={form.job_title}
                onChange={(e) => set("job_title", e.target.value)} />
            </div>
            <div>
              <label htmlFor="payroll-employees-3" className={labelCls}>Prénom *</label>
              <input id="payroll-employees-3" className={inputCls} placeholder="ex. Koffi"
                value={form.first_name}
                onChange={(e) => set("first_name", e.target.value)} />
            </div>
            <div>
              <label htmlFor="payroll-employees-4" className={labelCls}>Nom *</label>
              <input id="payroll-employees-4" className={inputCls} placeholder="ex. KOUASSI"
                value={form.last_name}
                onChange={(e) => set("last_name", e.target.value)} />
            </div>
            <div>
              <label htmlFor="payroll-employees-5" className={labelCls}>Situation familiale</label>
              <select id="payroll-employees-5" className={inputCls} value={form.marital_status}
                onChange={(e) => set("marital_status", e.target.value)}>
                {MARITAL.map((m) => (
                  <option key={m.value} value={m.value}>{m.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="payroll-employees-6" className={labelCls}>
                Personnes à charge (nombre d&apos;enfants)
              </label>
              <input id="payroll-employees-6" className={inputCls} type="number" min={0} placeholder="ex. 2"
                value={form.dependents}
                onChange={(e) => set("dependents", e.target.value)} />
              <p className="mt-1 text-tiny text-faint">
                +0,5 part fiscale par personne à charge (réduit l&apos;ITS).
              </p>
            </div>

            <div>
              <label htmlFor="payroll-employees-7" className={labelCls}>N° CNPS</label>
              <input id="payroll-employees-7" className={inputCls} placeholder="ex. 170002000001"
                value={form.cnps_number}
                onChange={(e) => set("cnps_number", e.target.value)} />
            </div>
            <div>
              <label htmlFor="payroll-employees-8" className={labelCls}>Structure de paie *</label>
              <select id="payroll-employees-8" className={inputCls} value={form.structure_id}
                onChange={(e) => set("structure_id", e.target.value)}>
                <option value="">— Choisir —</option>
                {structures.map((s) => (
                  <option key={s.id} value={s.id}>{s.name}</option>
                ))}
              </select>
              <p className="mt-1 text-tiny text-faint">
                Jeu de règles de calcul (barème ITS, CNPS) appliqué au salarié.
              </p>
            </div>
            <div>
              <label htmlFor="payroll-employees-9" className={labelCls}>
                Salaire de base mensuel (brut, FCFA)
              </label>
              <input id="payroll-employees-9" className={inputCls} type="number" min={0} placeholder="ex. 150000"
                value={form.wage}
                onChange={(e) => set("wage", e.target.value)} />
              <p className="mt-1 text-tiny text-faint">
                Montant de base imposable, avant primes et retenues.
              </p>
            </div>
            <div className="rounded-control bg-subtle px-3 py-2 text-small text-muted sm:col-span-2">
              Parts fiscales estimées : <b>{parts}</b> — RICF correspondante&nbsp;:{" "}
              <b>{((parts - 1) * 11000).toLocaleString("fr-FR")} FCFA</b>
            </div>
          </div>

          {error && <p className="text-body text-danger">{error}</p>}

          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Annuler</Button>
            </DialogClose>
            <Button onClick={submit} disabled={createEmployee.isPending}>
              {createEmployee.isPending ? "Création…" : "Créer le salarié"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog
        open={editEmployee !== null}
        onOpenChange={(value) => {
          if (!value) setEditEmployee(null);
        }}
      >
        <DialogContent className="max-w-3xl">
          <DialogHeader>
            <DialogTitle>
              Éditer {editEmployee?.full_name || editEmployee?.reference}
            </DialogTitle>
            <DialogDescription>
              Identité, coordonnées, pièces légales, bancaire et situation
              familiale. Les parts fiscales sont recalculées si vous les laissez
              vides.
            </DialogDescription>
          </DialogHeader>

          <div className="grid max-h-[65vh] gap-4 overflow-y-auto pr-1 sm:grid-cols-2">
            <div>
              <label htmlFor="payroll-employees-10" className={labelCls}>Matricule</label>
              <input id="payroll-employees-10"
                className={inputCls}
                value={editForm.reference}
                onChange={(e) => setEdit("reference", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-11" className={labelCls}>Genre</label>
              <select id="payroll-employees-11"
                className={inputCls}
                value={editForm.gender}
                onChange={(e) => setEdit("gender", e.target.value)}
              >
                <option value="unset">Non précisé</option>
                <option value="male">Homme</option>
                <option value="female">Femme</option>
              </select>
            </div>
            <div>
              <label htmlFor="payroll-employees-12" className={labelCls}>Prénom *</label>
              <input id="payroll-employees-12"
                className={inputCls}
                value={editForm.first_name}
                onChange={(e) => setEdit("first_name", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-13" className={labelCls}>Nom *</label>
              <input id="payroll-employees-13"
                className={inputCls}
                value={editForm.last_name}
                onChange={(e) => setEdit("last_name", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-14" className={labelCls}>Date de naissance</label>
              <input id="payroll-employees-14"
                className={inputCls}
                type="date"
                value={editForm.birth_date}
                onChange={(e) => setEdit("birth_date", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-15" className={labelCls}>Situation familiale</label>
              <select id="payroll-employees-15"
                className={inputCls}
                value={editForm.marital_status}
                onChange={(e) => setEdit("marital_status", e.target.value)}
              >
                {MARITAL.map((m) => (
                  <option key={m.value} value={m.value}>
                    {m.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="payroll-employees-16" className={labelCls}>Personnes à charge</label>
              <input id="payroll-employees-16"
                className={inputCls}
                type="number"
                min={0}
                value={editForm.dependents}
                onChange={(e) => setEdit("dependents", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-17" className={labelCls}>Parts fiscales</label>
              <input id="payroll-employees-17"
                className={inputCls}
                type="number"
                min={0}
                step="0.5"
                placeholder="calcul automatique"
                value={editForm.tax_parts}
                onChange={(e) => setEdit("tax_parts", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-18" className={labelCls}>Emploi</label>
              <input id="payroll-employees-18"
                className={inputCls}
                value={editForm.job_title}
                onChange={(e) => setEdit("job_title", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-19" className={labelCls}>Service / département</label>
              <input id="payroll-employees-19"
                className={inputCls}
                value={editForm.department}
                onChange={(e) => setEdit("department", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-20" className={labelCls}>Date d&apos;embauche</label>
              <input id="payroll-employees-20"
                className={inputCls}
                type="date"
                value={editForm.hire_date}
                onChange={(e) => setEdit("hire_date", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-21" className={labelCls}>Date de fin</label>
              <input id="payroll-employees-21"
                className={inputCls}
                type="date"
                value={editForm.end_date}
                onChange={(e) => setEdit("end_date", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-22" className={labelCls}>Téléphone</label>
              <input id="payroll-employees-22"
                className={inputCls}
                value={editForm.phone}
                onChange={(e) => setEdit("phone", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-23" className={labelCls}>E-mail</label>
              <input id="payroll-employees-23"
                className={inputCls}
                type="email"
                value={editForm.email}
                onChange={(e) => setEdit("email", e.target.value)}
              />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="payroll-employees-24" className={labelCls}>Adresse</label>
              <input id="payroll-employees-24"
                className={inputCls}
                value={editForm.address}
                onChange={(e) => setEdit("address", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-25" className={labelCls}>N° CNPS</label>
              <input id="payroll-employees-25"
                className={inputCls}
                value={editForm.cnps_number}
                onChange={(e) => setEdit("cnps_number", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-26" className={labelCls}>N° contribuable (NCC)</label>
              <input id="payroll-employees-26"
                className={inputCls}
                value={editForm.tax_id}
                onChange={(e) => setEdit("tax_id", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-27" className={labelCls}>Pièce d&apos;identité</label>
              <input id="payroll-employees-27"
                className={inputCls}
                value={editForm.id_number}
                onChange={(e) => setEdit("id_number", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-28" className={labelCls}>Mode de paiement</label>
              <input id="payroll-employees-28"
                className={inputCls}
                placeholder="virement, mobile money…"
                value={editForm.payment_method}
                onChange={(e) => setEdit("payment_method", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-29" className={labelCls}>Banque</label>
              <input id="payroll-employees-29"
                className={inputCls}
                value={editForm.bank_name}
                onChange={(e) => setEdit("bank_name", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-30" className={labelCls}>Compte bancaire</label>
              <input id="payroll-employees-30"
                className={inputCls}
                value={editForm.bank_account}
                onChange={(e) => setEdit("bank_account", e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="payroll-employees-31" className={labelCls}>N° CMU</label>
              <input id="payroll-employees-31"
                className={inputCls}
                value={editForm.cmu_number}
                onChange={(e) => setEdit("cmu_number", e.target.value)}
              />
            </div>
            <div className="flex flex-col justify-end gap-2 pb-1">
              <label className="flex items-center gap-2 text-small text-ink">
                <input
                  type="checkbox"
                  className="h-4 w-4"
                  checked={editForm.is_expatriate}
                  onChange={(e) => setEdit("is_expatriate", e.target.checked)}
                />
                Salarié expatrié
              </label>
              <label className="flex items-center gap-2 text-small text-ink">
                <input
                  type="checkbox"
                  className="h-4 w-4"
                  checked={editForm.cmu_spouse_covered}
                  onChange={(e) => setEdit("cmu_spouse_covered", e.target.checked)}
                />
                Conjoint couvert CMU
              </label>
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="payroll-employees-32" className={labelCls}>Notes</label>
              <textarea id="payroll-employees-32"
                className={`${inputCls} min-h-20`}
                value={editForm.notes}
                onChange={(e) => setEdit("notes", e.target.value)}
              />
            </div>
          </div>

          {editError && <p className="text-body text-danger">{editError}</p>}

          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Annuler</Button>
            </DialogClose>
            <Button onClick={submitEdit} disabled={updateEmployee.isPending}>
              {updateEmployee.isPending ? "Enregistrement…" : "Enregistrer"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog
        open={deletionEmployeeId !== null}
        onOpenChange={(value) => {
          if (!value) setDeletionEmployeeId(null);
        }}
      >
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle>
              Supprimer {deletionEmployee?.full_name || deletionEmployee?.reference}
            </DialogTitle>
            <DialogDescription>
              La suppression est soumise à trois validations obligatoires et
              distinctes : Admin, puis Manager, puis SuperAdmin. La fiche est
              conservée en statut « Supprimé » pour l&apos;audit social.
            </DialogDescription>
          </DialogHeader>

          {deletionEmployee && (
            <div className="space-y-4">
              <div className="rounded-control bg-warning-soft px-4 py-3 text-small text-warning">
                <ShieldCheck className="mr-1 inline h-4 w-4" />
                Aucune suppression directe n&apos;est possible. Les bulletins et
                contrats restent conservés.
              </div>

              {deletionRequest?.reason && (
                <p className="text-small text-muted">
                  <b>Motif de la demande :</b> {deletionRequest.reason}
                </p>
              )}

              <div className="space-y-2 rounded-control border border-line p-3">
                {[
                  {
                    level: "admin",
                    by: deletionRequest?.admin_approved_by_name,
                    at: deletionRequest?.admin_approved_at,
                  },
                  {
                    level: "manager",
                    by: deletionRequest?.manager_approved_by_name,
                    at: deletionRequest?.manager_approved_at,
                  },
                  {
                    level: "superadmin",
                    by: deletionRequest?.superadmin_approved_by_name,
                    at: deletionRequest?.superadmin_approved_at,
                  },
                ].map((step, index) => {
                  const done = Boolean(step.at);
                  const current =
                    deletionRequest?.status === "pending" &&
                    deletionRequest.next_step === step.level;
                  return (
                    <div
                      key={step.level}
                      className={`flex items-center gap-3 rounded-control px-2 py-1.5 ${
                        current ? "bg-primary-soft" : ""
                      }`}
                    >
                      <span
                        className={`flex h-6 w-6 items-center justify-center rounded-full text-tiny font-semibold ${
                          done
                            ? "bg-success text-white"
                            : current
                              ? "bg-primary text-white"
                              : "bg-subtle text-muted"
                        }`}
                      >
                        {done ? "✓" : index + 1}
                      </span>
                      <span className="flex-1 text-small">
                        <b>{LEVEL_LABEL[step.level]}</b>
                        {step.by ? ` — ${step.by}` : " — en attente"}
                        {current && (
                          <span className="ml-2 text-tiny text-primary">
                            prochaine validation
                          </span>
                        )}
                      </span>
                      {step.at && (
                        <span className="text-tiny text-faint">
                          {new Date(step.at).toLocaleDateString("fr-FR")}
                        </span>
                      )}
                    </div>
                  );
                })}
              </div>


              {deletionRequest?.status === "rejected" && (
                <div className="rounded-control bg-danger-soft px-3 py-2 text-small text-danger">
                  Demande refusée par {deletionRequest.rejected_by_name || "un validateur"}
                  {deletionRequest.rejection_reason
                    ? ` — ${deletionRequest.rejection_reason}`
                    : ""}
                </div>
              )}
              {deletionRequest?.status === "cancelled" && (
                <div className="rounded-control bg-subtle px-3 py-2 text-small text-muted">
                  Demande annulée.
                </div>
              )}

              {deletionRequest?.status === "pending" ? (
                <>
                  <div>
                    <label htmlFor="payroll-employees-33" className={labelCls}>
                      Motif (facultatif pour une validation, recommandé pour un refus)
                    </label>
                    <textarea id="payroll-employees-33"
                      className={`${inputCls} min-h-20`}
                      value={deletionReason}
                      onChange={(e) => setDeletionReason(e.target.value)}
                      placeholder="Ex. fin de contrat, doublon de fiche…"
                    />
                  </div>
                  {deletionError && (
                    <p className="text-body text-danger">{deletionError}</p>
                  )}
                  <DialogFooter>
                    <DialogClose asChild>
                      <Button variant="outline">Fermer</Button>
                    </DialogClose>
                    {canDelete && (
                      <Button
                        variant="outline"
                        onClick={cancelCurrentRequest}
                        disabled={cancelDeletion.isPending}
                      >
                        Annuler la demande
                      </Button>
                    )}
                    {canApproveLevel(deletionRequest.next_step) && (
                      <Button
                        variant="outline"
                        onClick={rejectCurrentRequest}
                        disabled={rejectDeletion.isPending}
                      >
                        Refuser
                      </Button>
                    )}
                    <Button
                      onClick={approveCurrentStep}
                      disabled={
                        !canApproveLevel(deletionRequest.next_step) ||
                        approveDeletion.isPending
                      }
                    >
                      {canApproveLevel(deletionRequest.next_step)
                        ? `Valider ${LEVEL_LABEL[deletionRequest.next_step ?? ""] ?? ""}`
                        : `En attente : ${LEVEL_LABEL[deletionRequest.next_step ?? ""] ?? ""}`}
                    </Button>
                  </DialogFooter>
                </>
              ) : (
                <>
                  <div>
                    <label htmlFor="payroll-employees-34" className={labelCls}>Motif de la suppression</label>
                    <textarea id="payroll-employees-34"
                      className={`${inputCls} min-h-20`}
                      value={deletionReason}
                      onChange={(e) => setDeletionReason(e.target.value)}
                      placeholder="Ex. fin de collaboration, suppression d'une fiche en doublon…"
                    />
                  </div>
                  {deletionError && (
                    <p className="text-body text-danger">{deletionError}</p>
                  )}
                  <DialogFooter>
                    <DialogClose asChild>
                      <Button variant="outline">Annuler</Button>
                    </DialogClose>
                    <Button
                      onClick={submitDeletionRequest}
                      disabled={requestDeletion.isPending}
                    >
                      {requestDeletion.isPending
                        ? "Envoi…"
                        : "Envoyer la demande de suppression"}
                    </Button>
                  </DialogFooter>
                </>
              )}
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

