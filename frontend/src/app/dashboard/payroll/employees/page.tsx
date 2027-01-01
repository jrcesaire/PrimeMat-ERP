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
import { Archive, Pencil, Plus, RotateCcw, ShieldCheck, Trash2 } from "lucide-react";

import { Notice } from "@/components/ui/notice";
import { StatePill } from "@/components/payroll/state-pill";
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
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NumberInput } from "@/components/ui/number-input";
import { PageHeader } from "@/components/ui/page-header";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { usePermission, useCurrentUser } from "@/hooks/useAuth";
import {
  useApplyPayrollSettings,
  useApproveEmployeeDeletion,
  useArchiveEmployee,
  useCancelEmployeeDeletion,
  useCreateEmployee,
  useEmployeesPage,
  usePayrollSettings,
  usePayrollStructures,
  useRejectEmployeeDeletion,
  useRequestEmployeeDeletion,
  useRestoreEmployee,
  useUpdateEmployee,
} from "@/hooks/usePayroll";
import { handleApiError } from "@/lib/api/client";
import { EMPLOYEE_STATES, estimateParts, estimateRicf } from "@/lib/payroll";
import { NO_SORT, type SortState } from "@/lib/table";
import type {
  PayrollEmployee,
  PayrollEmployeeCreate,
  PayrollEmployeeUpdate,
} from "@/lib/types";
import { formatCurrency, formatDate, formatNumber } from "@/lib/utils";

/** Taille de page de la liste (alignée sur les autres listes). */
const EMPLOYEE_PAGE_SIZE = 20;

const MARITAL = [
  { value: "single", label: "Célibataire" },
  { value: "married", label: "Marié(e)" },
  { value: "divorced", label: "Divorcé(e)" },
  { value: "widowed", label: "Veuf(ve)" },
];

/** Modes de paiement proposés ; une valeur saisie auparavant reste disponible. */
const PAYMENT_METHODS = ["virement", "mobile money", "espèces", "chèque"];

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

export default function EmployeesPage() {
  const { data: structures = [], isSuccess: structuresLoaded } = usePayrollStructures();
  const createEmployee = useCreateEmployee();
  const applySettings = useApplyPayrollSettings();

  // Liste paginée avec recherche et tri serveur (lot L1)
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [sort, setSort] = useState<SortState>(NO_SORT);
  const [page, setPage] = useState(1);

  const {
    data: employeePage,
    isLoading: isLoadingEmployees,
    error: loadError,
  } = useEmployeesPage({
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
  const [editErrors, setEditErrors] = useState<{
    first_name?: string;
    last_name?: string;
    form?: string;
  }>({});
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
        <span className="tabular-nums text-small text-muted">{employee.reference}</span>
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
        <span className="tabular-nums text-small text-muted">
          {employee.cnps_number || "—"}
        </span>
      ),
    },
    {
      key: "tax_parts",
      header: "Parts fiscales",
      align: "right",
      render: (employee) => (
        <span className="tabular-nums text-ink">{employee.tax_parts == null ? "—" : formatNumber(employee.tax_parts, 1)}</span>
      ),
    },
    {
      key: "status",
      header: "État",
      sortable: true,
      render: (employee) => (
        <span className="inline-flex flex-wrap items-center gap-1.5">
          <StatePill states={EMPLOYEE_STATES} state={employee.status} />
          {employee.deletion_request?.status === "pending" && (
            <span className="inline-flex rounded-chip bg-danger-soft px-2.5 py-0.5 text-tiny font-medium text-danger">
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
  const [formErrors, setFormErrors] = useState<{
    first_name?: string;
    last_name?: string;
    structure_id?: string;
    form?: string;
  }>({});

  const set = (key: string, value: string) =>
    setForm((prev) => ({ ...prev, [key]: value }));

  const openCreate = () => {
    setError(null);
    setNotice(null);
    setFormErrors({});
    setOpen(true);
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    const errors = {
      first_name: form.first_name.trim() ? undefined : "Indiquez le prénom.",
      last_name: form.last_name.trim() ? undefined : "Indiquez le nom.",
      structure_id: form.structure_id
        ? undefined
        : "Choisissez la structure de paie (jeu de règles applicable).",
    };
    setFormErrors(errors);
    if (errors.first_name || errors.last_name || errors.structure_id) return;
    const payload: PayrollEmployeeCreate = {
      // Matricule laissé vide → généré automatiquement (ordre d'entrée,
      // séquence « employee » de Paramètres → Séquences).
      reference: form.reference.trim() || undefined,
      first_name: form.first_name.trim(),
      last_name: form.last_name.trim(),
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
      setFormErrors({ form: handleApiError(err).message });
    }
  };

  const initStructure = async () => {
    setError(null);
    try {
      await applySettings.mutateAsync();
      setNotice("Structure de paie « Paie Côte d'Ivoire » créée.");
    } catch (err) {
      setError(handleApiError(err).message);
    }
  };

  const openEdit = (employee: PayrollEmployee) => {
    setEditErrors({});
    setEditEmployee(employee);
    setEditForm(toEditForm(employee));
  };

  const setEdit = (key: keyof EditForm, value: string | boolean) =>
    setEditForm((prev) => ({ ...prev, [key]: value }));

  const submitEdit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!editEmployee) return;
    const errors = {
      first_name: editForm.first_name.trim() ? undefined : "Indiquez le prénom.",
      last_name: editForm.last_name.trim() ? undefined : "Indiquez le nom.",
    };
    setEditErrors(errors);
    if (errors.first_name || errors.last_name) return;
    const payload: PayrollEmployeeUpdate = {
      reference: editForm.reference.trim() || editEmployee.reference,
      first_name: editForm.first_name.trim(),
      last_name: editForm.last_name.trim(),
      gender: editForm.gender || "unset",
      birth_date: editForm.birth_date || null,
      marital_status: editForm.marital_status || "single",
      dependents: editForm.dependents === "" ? 0 : Number(editForm.dependents),
      tax_parts: editForm.tax_parts === "" ? undefined : Number(editForm.tax_parts),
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
      setNotice(
        `Fiche de « ${editForm.first_name} ${editForm.last_name} » mise à jour.`,
      );
      setEditEmployee(null);
    } catch (err) {
      setEditErrors({ form: handleApiError(err).message });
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
    setError(null);
    setNotice(null);
    try {
      await archiveEmployee.mutateAsync(employee.id);
      setNotice(`Salarié « ${employee.full_name} » archivé.`);
    } catch (err) {
      setError(handleApiError(err).message);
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
    setError(null);
    setNotice(null);
    try {
      await restoreEmployee.mutateAsync(employee.id);
      setNotice(`Salarié « ${employee.full_name} » rétabli.`);
    } catch (err) {
      setError(handleApiError(err).message);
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
      setDeletionError(handleApiError(err).message);
    }
  };

  const approveCurrentStep = async () => {
    if (!deletionRequest) return;
    const validated = LEVEL_LABEL[deletionRequest.next_step ?? ""] ?? "";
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
          `Validation ${validated} enregistrée. Prochain niveau : ` +
            `${LEVEL_LABEL[updated.next_step ?? ""] ?? "—"}.`,
        );
      }
    } catch (err) {
      setDeletionError(handleApiError(err).message);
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
      setNotice(
        `Demande de suppression de « ${deletionRequest.employee_name} » refusée.`,
      );
      setDeletionReason("");
    } catch (err) {
      setDeletionError(handleApiError(err).message);
    }
  };

  const cancelCurrentRequest = async () => {
    if (!deletionRequest) return;
    setDeletionError(null);
    try {
      await cancelDeletion.mutateAsync(deletionRequest.id);
      setNotice(
        `Demande de suppression de « ${deletionRequest.employee_name} » annulée.`,
      );
    } catch (err) {
      setDeletionError(handleApiError(err).message);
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

  const { data: settings } = usePayrollSettings();
  const parts = estimateParts(
    form.marital_status,
    Number(form.dependents),
    settings?.max_tax_parts,
  );
  const editPaymentMethods =
    editForm.payment_method && !PAYMENT_METHODS.includes(editForm.payment_method)
      ? [editForm.payment_method, ...PAYMENT_METHODS]
      : PAYMENT_METHODS;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Employés"
        subtitle="Registre du personnel. Les paramètres de paie sont définis à la création."
        actions={
          <Button onClick={openCreate}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Nouveau salarié
          </Button>
        }
      />

      {notice && <Notice tone="success">{notice}</Notice>}
      {error && <Notice tone="danger">{error}</Notice>}

      {structuresLoaded && structures.length === 0 && (
        <Card className="border-warning/35 bg-warning-soft p-5">
          <h2 className="text-body font-semibold text-warning">
            Aucune structure de paie
          </h2>
          <p className="mt-1 text-body text-warning">
            Créez la structure par défaut (« Paie Côte d&apos;Ivoire » : barème ITS
            2026, CNPS plafonnée) pour pouvoir enregistrer des salariés.
          </p>
          <Button
            className="mt-3"
            onClick={initStructure}
            loading={applySettings.isPending}
          >
            Initialiser la structure de paie
          </Button>
        </Card>
      )}

      <EntityTable
        columns={employeeColumns}
        rows={employeeRows}
        rowKey={(employee) => employee.id}
        loading={isLoadingEmployees}
        error={loadError ? handleApiError(loadError).message : null}
        emptyLabel={
          debouncedSearch
            ? "Aucun salarié ne correspond à cette recherche."
            : "Aucun salarié enregistré. Cliquez sur « Nouveau salarié »."
        }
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
              Identité, situation familiale et paramètres de paie (salaire de base et
              structure de règles).
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={submit} noValidate className="grid gap-4">
            <div className="grid max-h-[60vh] gap-4 overflow-y-auto p-1 sm:grid-cols-2">
              <Field label="Prénom" required error={formErrors.first_name}>
                {({ id, describedBy, invalid }) => (
                  <Input
                    id={id}
                    aria-describedby={describedBy}
                    invalid={invalid}
                    placeholder="ex. Koffi"
                    value={form.first_name}
                    onChange={(e) => set("first_name", e.target.value)}
                  />
                )}
              </Field>
              <Field label="Nom" required error={formErrors.last_name}>
                {({ id, describedBy, invalid }) => (
                  <Input
                    id={id}
                    aria-describedby={describedBy}
                    invalid={invalid}
                    placeholder="ex. KOUASSI"
                    value={form.last_name}
                    onChange={(e) => set("last_name", e.target.value)}
                  />
                )}
              </Field>
              <Field label="Emploi">
                {({ id }) => (
                  <Input
                    id={id}
                    placeholder="ex. Chef d'équipe"
                    value={form.job_title}
                    onChange={(e) => set("job_title", e.target.value)}
                  />
                )}
              </Field>
              <Field
                label="Matricule"
                hint="Laissez vide pour une numérotation automatique, réglable dans Paramètres → Séquences."
              >
                {({ id, describedBy }) => (
                  <Input
                    id={id}
                    aria-describedby={describedBy}
                    placeholder="généré automatiquement"
                    value={form.reference}
                    onChange={(e) => set("reference", e.target.value)}
                  />
                )}
              </Field>
              <Field label="Situation familiale">
                {({ id }) => (
                  <Select
                    id={id}
                    value={form.marital_status}
                    onChange={(e) => set("marital_status", e.target.value)}
                  >
                    {MARITAL.map((m) => (
                      <option key={m.value} value={m.value}>
                        {m.label}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
              <Field
                label="Personnes à charge (nombre d'enfants)"
                hint="Une demi-part fiscale par personne à charge, ce qui réduit l'ITS."
              >
                {({ id, describedBy }) => (
                  <NumberInput
                    id={id}
                    aria-describedby={describedBy}
                    placeholder="ex. 2"
                    value={form.dependents}
                    onChange={(_, raw) => set("dependents", raw)}
                  />
                )}
              </Field>
              <Field
                label="Structure de paie"
                required
                hint="Règles de calcul (barème ITS, CNPS) appliquées au salarié."
                error={formErrors.structure_id}
              >
                {({ id, describedBy, invalid }) => (
                  <Select
                    id={id}
                    aria-describedby={describedBy}
                    invalid={invalid}
                    value={form.structure_id}
                    onChange={(e) => set("structure_id", e.target.value)}
                  >
                    <option value="">— Choisir —</option>
                    {structures.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
              <Field
                label="Salaire de base mensuel (brut, FCFA)"
                hint="Montant de base imposable, avant primes et retenues."
              >
                {({ id, describedBy }) => (
                  <NumberInput
                    id={id}
                    aria-describedby={describedBy}
                    placeholder="ex. 150000"
                    value={form.wage}
                    onChange={(_, raw) => set("wage", raw)}
                  />
                )}
              </Field>
              <Field label="N° CNPS">
                {({ id }) => (
                  <Input
                    id={id}
                    placeholder="ex. 170002000001"
                    value={form.cnps_number}
                    onChange={(e) => set("cnps_number", e.target.value)}
                  />
                )}
              </Field>
              <p className="rounded-control bg-subtle px-3 py-2 text-small text-muted sm:col-span-2">
                Parts fiscales estimées :{" "}
                <b className="text-ink">{formatNumber(parts, 1)}</b>
                {settings && (
                  <>
                    {" "}
                    — réduction d&apos;impôt (RICF) :{" "}
                    <b className="text-ink">
                      {formatCurrency(estimateRicf(parts, settings.ricf_per_half_part))}
                    </b>{" "}
                    par mois
                  </>
                )}
              </p>
            </div>

            {formErrors.form && <Notice tone="danger">{formErrors.form}</Notice>}

            <DialogFooter>
              <DialogClose asChild>
                <Button type="button" variant="outline">
                  Annuler
                </Button>
              </DialogClose>
              <Button type="submit" loading={createEmployee.isPending}>
                Créer le salarié
              </Button>
            </DialogFooter>
          </form>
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
              Identité, coordonnées, emploi, situation familiale, protection sociale et
              paiement.
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={submitEdit} noValidate className="grid gap-4">
            <div className="max-h-[60vh] space-y-6 overflow-y-auto p-1">
              <fieldset className="grid gap-4 sm:grid-cols-2">
                <legend className="mb-3 text-body font-semibold text-ink">
                  Identité
                </legend>
                <Field label="Prénom" required error={editErrors.first_name}>
                  {({ id, describedBy, invalid }) => (
                    <Input
                      id={id}
                      aria-describedby={describedBy}
                      invalid={invalid}
                      value={editForm.first_name}
                      onChange={(e) => setEdit("first_name", e.target.value)}
                    />
                  )}
                </Field>
                <Field label="Nom" required error={editErrors.last_name}>
                  {({ id, describedBy, invalid }) => (
                    <Input
                      id={id}
                      aria-describedby={describedBy}
                      invalid={invalid}
                      value={editForm.last_name}
                      onChange={(e) => setEdit("last_name", e.target.value)}
                    />
                  )}
                </Field>
                <Field label="Matricule">
                  {({ id }) => (
                    <Input
                      id={id}
                      value={editForm.reference}
                      onChange={(e) => setEdit("reference", e.target.value)}
                    />
                  )}
                </Field>
                <Field label="Genre">
                  {({ id }) => (
                    <Select
                      id={id}
                      value={editForm.gender}
                      onChange={(e) => setEdit("gender", e.target.value)}
                    >
                      <option value="unset">Non précisé</option>
                      <option value="male">Homme</option>
                      <option value="female">Femme</option>
                    </Select>
                  )}
                </Field>
                <Field label="Date de naissance">
                  {({ id }) => (
                    <Input
                      id={id}
                      type="date"
                      value={editForm.birth_date}
                      onChange={(e) => setEdit("birth_date", e.target.value)}
                    />
                  )}
                </Field>
                <Field label="Pièce d'identité">
                  {({ id }) => (
                    <Input
                      id={id}
                      value={editForm.id_number}
                      onChange={(e) => setEdit("id_number", e.target.value)}
                    />
                  )}
                </Field>
              </fieldset>
              <fieldset className="grid gap-4 sm:grid-cols-2">
                <legend className="mb-3 text-body font-semibold text-ink">
                  Coordonnées
                </legend>
                <Field label="Téléphone">
                  {({ id }) => (
                    <Input
                      id={id}
                      type="tel"
                      value={editForm.phone}
                      onChange={(e) => setEdit("phone", e.target.value)}
                    />
                  )}
                </Field>
                <Field label="E-mail">
                  {({ id }) => (
                    <Input
                      id={id}
                      type="email"
                      value={editForm.email}
                      onChange={(e) => setEdit("email", e.target.value)}
                    />
                  )}
                </Field>
                <Field label="Adresse" className="sm:col-span-2">
                  {({ id }) => (
                    <Input
                      id={id}
                      value={editForm.address}
                      onChange={(e) => setEdit("address", e.target.value)}
                    />
                  )}
                </Field>
              </fieldset>
              <fieldset className="grid gap-4 sm:grid-cols-2">
                <legend className="mb-3 text-body font-semibold text-ink">
                  Emploi
                </legend>
                <Field label="Emploi">
                  {({ id }) => (
                    <Input
                      id={id}
                      value={editForm.job_title}
                      onChange={(e) => setEdit("job_title", e.target.value)}
                    />
                  )}
                </Field>
                <Field label="Service / département">
                  {({ id }) => (
                    <Input
                      id={id}
                      value={editForm.department}
                      onChange={(e) => setEdit("department", e.target.value)}
                    />
                  )}
                </Field>
                <Field label="Date d'embauche">
                  {({ id }) => (
                    <Input
                      id={id}
                      type="date"
                      value={editForm.hire_date}
                      onChange={(e) => setEdit("hire_date", e.target.value)}
                    />
                  )}
                </Field>
                <Field label="Date de fin">
                  {({ id }) => (
                    <Input
                      id={id}
                      type="date"
                      min={editForm.hire_date || undefined}
                      value={editForm.end_date}
                      onChange={(e) => setEdit("end_date", e.target.value)}
                    />
                  )}
                </Field>
                <label className="flex min-h-6 items-center gap-2 text-body text-ink">
                  <input
                    type="checkbox"
                    checked={editForm.is_expatriate}
                    onChange={(e) => setEdit("is_expatriate", e.target.checked)}
                  />
                  Salarié expatrié
                </label>
              </fieldset>
              <fieldset className="grid gap-4 sm:grid-cols-2">
                <legend className="mb-3 text-body font-semibold text-ink">
                  Situation familiale et impôt
                </legend>
                <Field label="Situation familiale">
                  {({ id }) => (
                    <Select
                      id={id}
                      value={editForm.marital_status}
                      onChange={(e) => setEdit("marital_status", e.target.value)}
                    >
                      {MARITAL.map((m) => (
                        <option key={m.value} value={m.value}>
                          {m.label}
                        </option>
                      ))}
                    </Select>
                  )}
                </Field>
                <Field label="Personnes à charge">
                  {({ id }) => (
                    <NumberInput
                      id={id}
                      value={editForm.dependents}
                      onChange={(_, raw) => setEdit("dependents", raw)}
                    />
                  )}
                </Field>
                <Field label="Parts fiscales" hint="Laissez vide pour les recalculer.">
                  {({ id, describedBy }) => (
                    <NumberInput
                      id={id}
                      aria-describedby={describedBy}
                      placeholder="calcul automatique"
                      value={editForm.tax_parts}
                      onChange={(_, raw) => setEdit("tax_parts", raw)}
                    />
                  )}
                </Field>
                <Field label="N° contribuable (NCC)">
                  {({ id }) => (
                    <Input
                      id={id}
                      value={editForm.tax_id}
                      onChange={(e) => setEdit("tax_id", e.target.value)}
                    />
                  )}
                </Field>
              </fieldset>
              <fieldset className="grid gap-4 sm:grid-cols-2">
                <legend className="mb-3 text-body font-semibold text-ink">
                  Protection sociale
                </legend>
                <Field label="N° CNPS">
                  {({ id }) => (
                    <Input
                      id={id}
                      value={editForm.cnps_number}
                      onChange={(e) => setEdit("cnps_number", e.target.value)}
                    />
                  )}
                </Field>
                <Field label="N° CMU">
                  {({ id }) => (
                    <Input
                      id={id}
                      value={editForm.cmu_number}
                      onChange={(e) => setEdit("cmu_number", e.target.value)}
                    />
                  )}
                </Field>
                <label className="flex min-h-6 items-center gap-2 text-body text-ink">
                  <input
                    type="checkbox"
                    checked={editForm.cmu_spouse_covered}
                    onChange={(e) => setEdit("cmu_spouse_covered", e.target.checked)}
                  />
                  Conjoint couvert par la CMU
                </label>
              </fieldset>
              <fieldset className="grid gap-4 sm:grid-cols-2">
                <legend className="mb-3 text-body font-semibold text-ink">
                  Paiement
                </legend>
                <Field label="Mode de paiement">
                  {({ id }) => (
                    <Select
                      id={id}
                      value={editForm.payment_method}
                      onChange={(e) => setEdit("payment_method", e.target.value)}
                    >
                      <option value="">Non précisé</option>
                      {editPaymentMethods.map((method) => (
                        <option key={method} value={method}>
                          {method.charAt(0).toUpperCase() + method.slice(1)}
                        </option>
                      ))}
                    </Select>
                  )}
                </Field>
                <Field label="Banque">
                  {({ id }) => (
                    <Input
                      id={id}
                      value={editForm.bank_name}
                      onChange={(e) => setEdit("bank_name", e.target.value)}
                    />
                  )}
                </Field>
                <Field label="Compte bancaire" className="sm:col-span-2">
                  {({ id }) => (
                    <Input
                      id={id}
                      value={editForm.bank_account}
                      onChange={(e) => setEdit("bank_account", e.target.value)}
                    />
                  )}
                </Field>
              </fieldset>
              <Field label="Notes">
                {({ id }) => (
                  <Textarea
                    id={id}
                    rows={3}
                    value={editForm.notes}
                    onChange={(e) => setEdit("notes", e.target.value)}
                  />
                )}
              </Field>
            </div>

            {editErrors.form && <Notice tone="danger">{editErrors.form}</Notice>}

            <DialogFooter>
              <DialogClose asChild>
                <Button type="button" variant="outline">
                  Annuler
                </Button>
              </DialogClose>
              <Button type="submit" loading={updateEmployee.isPending}>
                Enregistrer
              </Button>
            </DialogFooter>
          </form>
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
              La suppression est soumise à trois validations obligatoires et distinctes
              : Admin, puis Manager, puis SuperAdmin. La fiche est conservée en statut «
              Supprimé » pour l&apos;audit social.
            </DialogDescription>
          </DialogHeader>

          {deletionEmployee && (
            <div className="space-y-4">
              <p className="flex items-start gap-2 rounded-control bg-warning-soft px-4 py-3 text-small text-warning">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                Aucune suppression directe n&apos;est possible. Les bulletins et
                contrats restent conservés.
              </p>

              {deletionRequest?.reason && (
                <p className="text-small text-muted">
                  <b>Motif de la demande :</b> {deletionRequest.reason}
                </p>
              )}

              <ol className="space-y-2 rounded-control border border-line p-3">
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
                    <li
                      key={step.level}
                      aria-current={current ? "step" : undefined}
                      className={`flex items-center gap-3 rounded-control px-2 py-1.5 ${
                        current ? "bg-primary-soft" : ""
                      }`}
                    >
                      <span
                        aria-hidden="true"
                        className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-tiny font-semibold ${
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
                        {step.by
                          ? ` — ${step.by}`
                          : done
                            ? " — validé"
                            : " — en attente"}
                        {current && (
                          <span className="ml-2 text-tiny text-primary">
                            prochaine validation
                          </span>
                        )}
                      </span>
                      {step.at && (
                        <span className="text-tiny text-muted">
                          {formatDate(step.at)}
                        </span>
                      )}
                    </li>
                  );
                })}
              </ol>

              {deletionRequest?.status === "rejected" && (
                <div className="rounded-control bg-danger-soft px-3 py-2 text-small text-danger">
                  Demande refusée par{" "}
                  {deletionRequest.rejected_by_name || "un validateur"}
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
                  <Field label="Motif (facultatif pour une validation, recommandé pour un refus)">
                    {({ id }) => (
                      <Textarea
                        id={id}
                        rows={3}
                        placeholder="Ex. fin de contrat, doublon de fiche…"
                        value={deletionReason}
                        onChange={(e) => setDeletionReason(e.target.value)}
                      />
                    )}
                  </Field>
                  {deletionError && <Notice tone="danger">{deletionError}</Notice>}
                  <DialogFooter>
                    <DialogClose asChild>
                      <Button variant="outline">Fermer</Button>
                    </DialogClose>
                    {canDelete && (
                      <Button
                        variant="outline"
                        onClick={cancelCurrentRequest}
                        loading={cancelDeletion.isPending}
                      >
                        Annuler la demande
                      </Button>
                    )}
                    {canApproveLevel(deletionRequest.next_step) && (
                      <Button
                        variant="outline"
                        onClick={rejectCurrentRequest}
                        loading={rejectDeletion.isPending}
                      >
                        Refuser
                      </Button>
                    )}
                    <Button
                      onClick={approveCurrentStep}
                      disabled={!canApproveLevel(deletionRequest.next_step)}
                      loading={approveDeletion.isPending}
                    >
                      {canApproveLevel(deletionRequest.next_step)
                        ? `Valider (niveau ${LEVEL_LABEL[deletionRequest.next_step ?? ""] ?? ""})`
                        : `En attente : ${LEVEL_LABEL[deletionRequest.next_step ?? ""] ?? ""}`}
                    </Button>
                  </DialogFooter>
                </>
              ) : (
                <>
                  <Field label="Motif de la suppression">
                    {({ id }) => (
                      <Textarea
                        id={id}
                        rows={3}
                        placeholder="Ex. fin de collaboration, suppression d'une fiche en doublon…"
                        value={deletionReason}
                        onChange={(e) => setDeletionReason(e.target.value)}
                      />
                    )}
                  </Field>
                  {deletionError && <Notice tone="danger">{deletionError}</Notice>}
                  <DialogFooter>
                    <DialogClose asChild>
                      <Button variant="outline">Annuler</Button>
                    </DialogClose>
                    <Button
                      variant="destructive"
                      onClick={submitDeletionRequest}
                      loading={requestDeletion.isPending}
                    >
                      Envoyer la demande de suppression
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
