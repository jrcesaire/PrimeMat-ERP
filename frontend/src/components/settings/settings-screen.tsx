/**
 * Écran des paramètres système, rendu par les sous-routes
 * `/dashboard/settings/<section>` et exposé en sous-menu de l'entrée
 * « Paramètres » de la sidebar (cf. `components/layout/sidebar.tsx`).
 *
 * - general    : entreprise + informations de l'application
 * - documents  : nomenclature, filigrane, CGV
 * - categories : familles du catalogue
 * - modules    : activation / désactivation des modules (superadmin)
 * - users      : comptes, rôles et droits d'accès (RBAC)
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import {
  Boxes,
  Building2,
  Check,
  ChevronDown,
  ImagePlus,
  Loader2,
  Lock,
  Pencil,
  Plus,
  Power,
  PowerOff,
  ShieldCheck,
  Trash2,
  UserRound,
  Users,
  X,
} from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiClient } from "@/lib/api/client";
import { COMPANY_KEY, useCurrentCompany, useCurrentUser } from "@/hooks/useAuth";
import { useModules, useModuleActions } from "@/hooks/useModules";
import type { Company, ModuleInfo } from "@/lib/types";
import { DocumentsTab } from "@/components/settings/documents-tab";
import { SequencesTab } from "@/components/settings/sequences-tab";
import { CatalogueSettings } from "@/components/settings/catalogue-settings";
import { EstablishmentsTab } from "@/components/settings/establishments-tab";
import {
  useConfirm,
  confirmDeleteOptions,
} from "@/components/ui/confirm";

interface SystemUser {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  phone?: string | null;
  is_active: boolean;
  is_superuser: boolean;
  company_id: number;
  created_at: string;
}

interface Paginated<T> {
  items: T[];
  total: number;
}

interface CompanyLite {
  id: number;
  name: string;
  code: string;
}

interface RoleLite {
  id: number;
  name: string;
  code: string;
  description?: string;
  is_system: boolean;
}

const MODULES_KEY = ["settings", "modules"];
const USERS_KEY = ["settings", "users"];
const ROLES_KEY = ["settings", "roles"];
const COMPANIES_KEY = ["settings", "companies"];

function moduleName(name: string): string {
  return name.charAt(0).toUpperCase() + name.slice(1);
}

export type SettingsSection =
  | "general"
  | "sequences"
  | "documents"
  | "categories"
  | "establishments"
  | "modules"
  | "users";

const SECTION_DESCRIPTIONS: Record<SettingsSection, string> = {
  general: "Configuration de l'application et de l'entreprise",
  sequences: "Nomenclature des références : matricules, pièces et documents",
  documents: "Filigrane et conditions de vente des documents",
  categories: "Familles, propriétés et unités de mesure du catalogue",
  establishments: "Succursales : création, identité et affectation des comptes",
  modules: "Activation et désactivation des modules métier",
  users: "Comptes utilisateurs, rôles et droits d'accès",
};

export function SettingsScreen({ section }: { section: SettingsSection }) {
  const queryClient = useQueryClient();
  const confirm = useConfirm();
  const { data: currentUser } = useCurrentUser();

  const canManageModules = currentUser?.is_superuser ?? false;
  const permissions = currentUser?.permissions ?? [];
  const canManageUsers =
    currentUser?.is_superuser === true ||
    permissions.includes("user:view") ||
    permissions.includes("user:create");
  const canEditUsers =
    currentUser?.is_superuser === true || permissions.includes("user:edit");
  const canDeleteUsers =
    currentUser?.is_superuser === true || permissions.includes("user:delete");
  const canCreateUsers =
    currentUser?.is_superuser === true || permissions.includes("user:create");

  const canManageCategories =
    currentUser?.is_superuser === true ||
    permissions.includes("category:view");

  // Établissements : le rail masque déjà l'entrée sans `agency:*` ; l'écran
  // ajoute le droit d'affecter des comptes (`user:edit`).
  const canManageEstablishments =
    currentUser?.is_superuser === true ||
    permissions.includes("agency:view") ||
    permissions.includes("agency:create");
  const canAssignUsers =
    currentUser?.is_superuser === true || permissions.includes("user:edit");

  const { data: appInfo } = useQuery({
    queryKey: ["core", "system", "info"],
    queryFn: async () => {
      const res = await apiClient.get("/core/system/info");
      return res.data as { name: string; version: string; environment: string; debug: boolean };
    },
  });

  // --- Informations de l'entreprise (onglet Général) ---
  const { data: company, isLoading: loadingCompany } = useCurrentCompany();
  const canEditCompany = currentUser?.is_superuser === true;
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [companyForm, setCompanyForm] = useState({
    name: "",
    code: "",
    establishment: "",
    slogan: "",
    phone: "",
    email: "",
    website: "",
    currency_code: "XOF",
    tax_country: "",
    street: "",
    city: "",
    country: "",
    ncc: "",
    rccm: "",
    share_capital: "",
    logo: null as string | null,
  });
  const [companyError, setCompanyError] = useState("");

  // Pré-remplit le formulaire quand l'entreprise est chargée
  useEffect(() => {
    if (!company) return;
    const addr = (company.address ?? {}) as Record<string, string>;
    setCompanyForm({
      name: company.name ?? "",
      code: company.code ?? "",
      establishment: company.establishment ?? "",
      slogan: company.slogan ?? "",
      phone: company.phone ?? "",
      email: company.email ?? "",
      website: company.website ?? "",
      currency_code: company.currency_code || "XOF",
      tax_country: company.tax_country ?? "",
      street: addr.street ?? "",
      city: addr.city ?? "",
      country: addr.country ?? "",
      ncc: company.ncc ?? "",
      rccm: company.rccm ?? "",
      share_capital: company.share_capital ?? "",
      logo: company.logo ?? null,
    });
  }, [company]);

  const handleLogoChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      setCompanyError("Le logo doit être une image (PNG, JPG, SVG...).");
      return;
    }
    if (file.size > 300 * 1024) {
      setCompanyError("Le logo ne doit pas dépasser 300 Ko.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      setCompanyForm((f) => ({ ...f, logo: reader.result as string }));
      setCompanyError("");
    };
    reader.onerror = () => setCompanyError("Impossible de lire le fichier.");
    reader.readAsDataURL(file);
  };

  const updateCompanyMut = useMutation({
    mutationFn: async () => {
      if (!company) throw new Error("Aucune entreprise chargée.");
      if (!companyForm.name.trim()) throw new Error("Le nom de l'entreprise est obligatoire.");
      if (!companyForm.code.trim()) throw new Error("Le code entreprise est obligatoire.");
      const res = await apiClient.put(`/core/companies/${company.id}`, {
        name: companyForm.name.trim(),
        code: companyForm.code.trim(),
        establishment: companyForm.establishment || null,
        slogan: companyForm.slogan || null,
        phone: companyForm.phone || null,
        email: companyForm.email || null,
        website: companyForm.website || null,
        currency_code: companyForm.currency_code,
        tax_country: companyForm.tax_country || null,
        address: {
          ...(company.address ?? {}),
          street: companyForm.street || null,
          city: companyForm.city || null,
          country: companyForm.country || null,
        },
        ncc: companyForm.ncc || null,
        rccm: companyForm.rccm || null,
        share_capital: companyForm.share_capital || null,
        logo: companyForm.logo,
      });
      return res.data as Company;
    },
    onSuccess: () => {
      setCompanyError("");
      // Rafraîchit l'entreprise partout (sidebar, header, formulaire)
      queryClient.invalidateQueries({ queryKey: COMPANY_KEY });
    },
  });

  const handleSaveCompany = async () => {
    try {
      await updateCompanyMut.mutateAsync();
    } catch (err: unknown) {
      setCompanyError(
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          (err instanceof Error ? err.message : "Erreur lors de l'enregistrement."),
      );
    }
  };

  // Modules (liste + actions)
  const { data: modules = [], isLoading: loadingModules } = useModules();
  const { activate, deactivate } = useModuleActions();

  // Utilisateurs / rôles / entreprises pour la gestion des comptes
  const { data: usersPage, isLoading: loadingUsers } = useQuery({
    queryKey: USERS_KEY,
    queryFn: async (): Promise<Paginated<SystemUser>> => {
      const res = await apiClient.get("/core/users/", { params: { limit: 200 } });
      return res.data;
    },
    enabled: canManageUsers,
  });
  const users = usersPage?.items ?? [];

  const { data: roles = [] } = useQuery({
    queryKey: ROLES_KEY,
    queryFn: async (): Promise<RoleLite[]> => {
      const res = await apiClient.get("/core/roles/");
      return res.data;
    },
    enabled: canManageUsers,
  });

  const { data: companies = [] } = useQuery({
    queryKey: COMPANIES_KEY,
    queryFn: async (): Promise<CompanyLite[]> => {
      const res = await apiClient.get("/core/companies/");
      return res.data;
    },
    enabled: canManageUsers,
  });

  // --- Formulaire de création d'utilisateur ---
  const [form, setForm] = useState({
    email: "",
    first_name: "",
    last_name: "",
    password: "",
    company_id: 0,
    role_ids: [] as number[],
  });
  const [error, setError] = useState("");
  // La liste des comptes est l'écran d'entrée de la section Utilisateurs : le
  // formulaire de création ne s'affiche qu'après « Nouvel utilisateur ».
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [createMsg, setCreateMsg] = useState("");

  const createUser = useMutation({
    mutationFn: async () => {
      // Un non-superadmin crée toujours dans sa propre entreprise
      const companyId =
        form.company_id || currentUser?.company_id || 0;
      if (companyId === 0) throw new Error("Veuillez sélectionner une entreprise.");
      if (!form.email || !form.first_name || !form.last_name || form.password.length < 8) {
        throw new Error("Renseignez : email, prénom, nom et un mot de passe (min. 8 caractères).");
      }
      const payload = {
        email: form.email,
        first_name: form.first_name,
        last_name: form.last_name,
        password: form.password,
        is_active: true,
        is_verified: true,
        company_id: companyId,
        role_ids: form.role_ids,
      };
      const res = await apiClient.post("/core/users/", payload);
      return res.data;
    },
    onSuccess: () => {
      const createdEmail = form.email;
      setError("");
      setForm({ email: "", first_name: "", last_name: "", password: "", company_id: 0, role_ids: [] });
      // Le formulaire se referme : la liste (rafraîchie) redevient l'écran courant.
      setShowCreateForm(false);
      setCreateMsg(`Compte créé : ${createdEmail}`);
      window.setTimeout(() => setCreateMsg(""), 6000);
      queryClient.invalidateQueries({ queryKey: USERS_KEY });
    },
  });

  // --- Édition / activation / suppression d'un utilisateur ---
  const [editingUser, setEditingUser] = useState<SystemUser | null>(null);
  const [editForm, setEditForm] = useState({
    email: "",
    first_name: "",
    last_name: "",
    phone: "",
    password: "",
    role_ids: [] as number[],
  });
  const [editError, setEditError] = useState("");

  const apiDetail = (err: unknown): string =>
    (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
    (err instanceof Error ? err.message : "Erreur inattendue.");

  const openEdit = async (u: SystemUser) => {
    setEditError("");
    setEditingUser(u);
    setEditForm({
      email: u.email,
      first_name: u.first_name,
      last_name: u.last_name,
      phone: u.phone ?? "",
      password: "",
      role_ids: [],
    });
    try {
      const res = await apiClient.get(`/core/users/${u.id}/roles`);
      setEditForm((f) => ({
        ...f,
        role_ids: (res.data as RoleLite[]).map((r) => r.id),
      }));
    } catch {
      // Rôles non pré-chargés : l'utilisateur pourra les sélectionner manuellement.
    }
  };

  const updateUser = useMutation({
    mutationFn: async () => {
      if (!editingUser) throw new Error("Aucun utilisateur sélectionné.");
      if (!editForm.email || !editForm.first_name || !editForm.last_name) {
        throw new Error("Renseignez : email, prénom et nom.");
      }
      if (editForm.password && editForm.password.length < 8) {
        throw new Error("Le mot de passe doit contenir au moins 8 caractères.");
      }
      const payload: Record<string, unknown> = {
        email: editForm.email,
        first_name: editForm.first_name,
        last_name: editForm.last_name,
        phone: editForm.phone || null,
        role_ids: editForm.role_ids,
      };
      if (editForm.password) payload.password = editForm.password;
      const res = await apiClient.put(`/core/users/${editingUser.id}`, payload);
      return res.data;
    },
    onSuccess: () => {
      setEditError("");
      setEditingUser(null);
      queryClient.invalidateQueries({ queryKey: USERS_KEY });
    },
  });

  const toggleUserActive = useMutation({
    mutationFn: async (u: SystemUser) => {
      const res = await apiClient.put(`/core/users/${u.id}`, {
        is_active: !u.is_active,
      });
      return res.data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: USERS_KEY }),
  });

  const deleteUser = useMutation({
    mutationFn: async (u: SystemUser) => {
      await apiClient.delete(`/core/users/${u.id}`);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: USERS_KEY }),
  });

  const handleToggleActive = async (u: SystemUser) => {
    try {
      await toggleUserActive.mutateAsync(u);
    } catch (err: unknown) {
      alert(apiDetail(err));
    }
  };

  const handleDelete = async (u: SystemUser) => {
    const label = `${u.first_name} ${u.last_name} (${u.email})`;
    const { confirmed } = await confirm({
      ...confirmDeleteOptions(`le compte de ${label}`),
      description:
        "Pour confirmer, retapez l'adresse e-mail du compte ci-dessous. Le compte sera définitivement supprimé et ses accès révoqués.",
      requireKeyword: u.email,
      keywordLabel: `Tapez « ${u.email} » pour confirmer`,
      confirmLabel: "Supprimer le compte",
    });
    if (!confirmed) {
      return;
    }
    try {
      await deleteUser.mutateAsync(u);
    } catch (err: unknown) {
      alert(apiDetail(err));
    }
  };

  const toggleModule = async (mod: ModuleInfo) => {
    if (!canManageModules) return;
    try {
      if (mod.status === "active") {
        await deactivate.mutateAsync(mod.name);
      } else {
        await activate.mutateAsync(mod.name);
      }
      queryClient.invalidateQueries({ queryKey: MODULES_KEY });
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      alert(detail || "Erreur lors de la modification du module.");
    }
  };

  const roleChipsForUser = (u: SystemUser) => {
    if (u.is_superuser) {
      return (
        <span className="inline-flex items-center gap-1 text-small text-info">
          <ShieldCheck className="h-3 w-3" /> Accès total (admin)
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 text-small text-muted">
        <Lock className="h-3 w-3 text-faint" /> Compte standard
      </span>
    );
  };

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-page font-semibold leading-tight">Paramètres</h1>
        <p className="text-muted">{SECTION_DESCRIPTIONS[section]}</p>
      </div>

      {section === "general" && (
        <div className="space-y-8">
          <Card className="p-6">
            <h2 className="mb-1 flex items-center gap-2 text-title font-semibold">
              <Building2 className="h-5 w-5 text-info" />
              Informations de l'entreprise
            </h2>
            <p className="mb-4 text-body text-muted">
              Ces informations identifient l'entreprise dans le tableau de bord et sur les
              documents. Le logo s'affiche dans la barre latérale.
            </p>

            {loadingCompany ? (
              <p className="flex items-center gap-2 text-muted">
                <Loader2 className="h-4 w-4 animate-spin" /> Chargement...
              </p>
            ) : !company ? (
              <p className="text-muted">Aucune entreprise associée à votre compte.</p>
            ) : (
              <div className="space-y-5">
                {/* Logo */}
                <div className="flex items-center gap-4">
                  {companyForm.logo ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={companyForm.logo}
                      alt="Logo de l'entreprise"
                      className="h-20 w-20 rounded-control border border-line bg-surface object-contain p-1"
                    />
                  ) : (
                    <div className="flex h-20 w-20 items-center justify-center rounded-control border-2 border-dashed border-line text-faint">
                      <ImagePlus className="h-6 w-6" />
                    </div>
                  )}
                  {canEditCompany && (
                    <div className="space-y-2">
                      <div className="flex gap-2">
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => fileInputRef.current?.click()}
                        >
                          <ImagePlus className="mr-1 h-4 w-4" />
                          {companyForm.logo ? "Changer le logo" : "Ajouter un logo"}
                        </Button>
                        {companyForm.logo && (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => setCompanyForm((f) => ({ ...f, logo: null }))}
                          >
                            <Trash2 className="mr-1 h-4 w-4" />
                            Retirer
                          </Button>
                        )}
                      </div>
                      <p className="text-small text-faint">PNG, JPG ou SVG — 300 Ko max.</p>
                      <input
                        ref={fileInputRef}
                        type="file"
                        accept="image/*"
                        className="hidden"
                        onChange={handleLogoChange}
                      />
                    </div>
                  )}
                </div>

                {/* Champs */}
                <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">
                  <div>
                    <label htmlFor="settings-settings-screen-1" className="mb-1 block text-body font-medium text-muted">
                      Nom de l'entreprise *
                    </label>
                    <Input id="settings-settings-screen-1"
                      value={companyForm.name}
                      disabled={!canEditCompany}
                      onChange={(e) => setCompanyForm({ ...companyForm, name: e.target.value })}
                      placeholder="Entreprise ABC"
                    />
                  </div>
                  <div>
                    <label htmlFor="settings-settings-screen-2" className="mb-1 block text-body font-medium text-muted">Code *</label>
                    <Input id="settings-settings-screen-2"
                      value={companyForm.code}
                      disabled={!canEditCompany}
                      onChange={(e) => setCompanyForm({ ...companyForm, code: e.target.value })}
                      placeholder="ABC"
                    />
                  </div>
                  <div>
                    <label htmlFor="settings-settings-screen-3" className="mb-1 block text-body font-medium text-muted">
                      Établissement
                    </label>
                    <Input id="settings-settings-screen-3"
                      value={companyForm.establishment}
                      disabled={!canEditCompany}
                      onChange={(e) =>
                        setCompanyForm({ ...companyForm, establishment: e.target.value })
                      }
                      placeholder="Ex : Agence principale"
                    />
                  </div>
                  <div>
                    <label htmlFor="settings-settings-screen-4" className="mb-1 block text-body font-medium text-muted">Téléphone</label>
                    <Input id="settings-settings-screen-4"
                      value={companyForm.phone}
                      disabled={!canEditCompany}
                      onChange={(e) => setCompanyForm({ ...companyForm, phone: e.target.value })}
                      placeholder="+225 07 00 00 00 00"
                    />
                  </div>
                  <div>
                    <label htmlFor="settings-settings-screen-5" className="mb-1 block text-body font-medium text-muted">Email</label>
                    <Input id="settings-settings-screen-5"
                      type="email"
                      value={companyForm.email}
                      disabled={!canEditCompany}
                      onChange={(e) => setCompanyForm({ ...companyForm, email: e.target.value })}
                      placeholder="contact@entreprise.com"
                    />
                  </div>
                  <div>
                    <label htmlFor="settings-settings-screen-6" className="mb-1 block text-body font-medium text-muted">Site web</label>
                    <Input id="settings-settings-screen-6"
                      value={companyForm.website}
                      disabled={!canEditCompany}
                      onChange={(e) => setCompanyForm({ ...companyForm, website: e.target.value })}
                      placeholder="https://..."
                    />
                  </div>
                  <div>
                    <label htmlFor="settings-settings-screen-7" className="mb-1 block text-body font-medium text-muted">
                      Devise (code ISO)
                    </label>
                    <Input id="settings-settings-screen-7"
                      value={companyForm.currency_code}
                      disabled={!canEditCompany}
                      maxLength={3}
                      onChange={(e) =>
                        setCompanyForm({ ...companyForm, currency_code: e.target.value.toUpperCase() })
                      }
                      placeholder="XOF"
                    />
                  </div>
                  <div>
                    <label htmlFor="settings-settings-screen-8" className="mb-1 block text-body font-medium text-muted">
                      Adresse — rue / quartier
                    </label>
                    <Input id="settings-settings-screen-8"
                      value={companyForm.street}
                      disabled={!canEditCompany}
                      onChange={(e) => setCompanyForm({ ...companyForm, street: e.target.value })}
                    />
                  </div>
                  <div>
                    <label htmlFor="settings-settings-screen-9" className="mb-1 block text-body font-medium text-muted">Ville</label>
                    <Input id="settings-settings-screen-9"
                      value={companyForm.city}
                      disabled={!canEditCompany}
                      onChange={(e) => setCompanyForm({ ...companyForm, city: e.target.value })}
                    />
                  </div>
                  <div>
                    <label htmlFor="settings-settings-screen-10" className="mb-1 block text-body font-medium text-muted">Pays</label>
                    <Input id="settings-settings-screen-10"
                      value={companyForm.country}
                      disabled={!canEditCompany}
                      onChange={(e) => setCompanyForm({ ...companyForm, country: e.target.value })}
                    />
                  </div>
                  <div>
                    <label htmlFor="settings-settings-screen-11" className="mb-1 block text-body font-medium text-muted">
                      Pays fiscal (code, ex. CI)
                    </label>
                    <Input id="settings-settings-screen-11"
                      value={companyForm.tax_country}
                      disabled={!canEditCompany}
                      maxLength={2}
                      onChange={(e) =>
                        setCompanyForm({ ...companyForm, tax_country: e.target.value.toUpperCase() })
                      }
                    />
                  </div>
                  <div className="sm:col-span-2 lg:col-span-3">
                    <label htmlFor="settings-settings-screen-12" className="mb-1 block text-body font-medium text-muted">
                      Slogan (affiché sur les documents)
                    </label>
                    <Input id="settings-settings-screen-12"
                      value={companyForm.slogan}
                      disabled={!canEditCompany}
                      onChange={(e) => setCompanyForm({ ...companyForm, slogan: e.target.value })}
                      placeholder="Ex : Construisez l'esprit tranquille !"
                    />
                  </div>
                </div>

                {/* Informations fiscales & légales */}
                <div>
                  <h3 className="mb-3 text-body font-semibold uppercase tracking-wide text-muted">
                    Informations fiscales &amp; légales
                  </h3>
                  <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
                    <div>
                      <label htmlFor="settings-settings-screen-13" className="mb-1 block text-body font-medium text-muted">
                        N° Compte Contribuable (NCC)
                      </label>
                      <Input id="settings-settings-screen-13"
                        value={companyForm.ncc}
                        disabled={!canEditCompany}
                        onChange={(e) => setCompanyForm({ ...companyForm, ncc: e.target.value })}
                        placeholder="Ex : 2400195 P"
                      />
                    </div>
                    <div>
                      <label htmlFor="settings-settings-screen-14" className="mb-1 block text-body font-medium text-muted">RCCM</label>
                      <Input id="settings-settings-screen-14"
                        value={companyForm.rccm}
                        disabled={!canEditCompany}
                        onChange={(e) => setCompanyForm({ ...companyForm, rccm: e.target.value })}
                        placeholder="Ex : CI-ABJ-2019-B-12345"
                      />
                    </div>
                    <div>
                      <label htmlFor="settings-settings-screen-15" className="mb-1 block text-body font-medium text-muted">
                        Capital social
                      </label>
                      <Input id="settings-settings-screen-15"
                        value={companyForm.share_capital}
                        disabled={!canEditCompany}
                        onChange={(e) =>
                          setCompanyForm({ ...companyForm, share_capital: e.target.value })
                        }
                        placeholder="Ex : 5 000 000 XOF"
                      />
                    </div>
                  </div>
                </div>

                {!canEditCompany && (
                  <p className="flex items-center gap-1 text-small text-faint">
                    <Lock className="h-3 w-3" /> Lecture seule — modification réservée au
                    superadministrateur.
                  </p>
                )}
                {companyError && <p className="text-body text-danger">{companyError}</p>}

                {canEditCompany && (
                  <div className="flex justify-end">
                    <Button onClick={handleSaveCompany} disabled={updateCompanyMut.isPending}>
                      {updateCompanyMut.isPending ? (
                        <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                      ) : null}
                      Enregistrer
                    </Button>
                  </div>
                )}
              </div>
            )}
          </Card>

          <Card className="p-6">
            <h2 className="mb-4 text-title font-semibold">Informations de l'application</h2>
            {appInfo ? (
              <div className="space-y-2">
                <div><span className="font-medium">Nom :</span> {appInfo.name}</div>
                <div><span className="font-medium">Version :</span> {appInfo.version}</div>
                <div><span className="font-medium">Environnement :</span> {appInfo.environment}</div>
                <div><span className="font-medium">Debug :</span> {appInfo.debug ? "Activé" : "Désactivé"}</div>
              </div>
            ) : (
              <p className="text-muted">Chargement...</p>
            )}
          </Card>
        </div>
      )}

      {section === "sequences" && <SequencesTab />}
      {section === "documents" && <DocumentsTab />}

      {section === "establishments" && canManageEstablishments && (
        <EstablishmentsTab
          isSuperuser={currentUser?.is_superuser === true}
          canAssign={canAssignUsers}
        />
      )}

      {section === "establishments" && !canManageEstablishments && (
        <Card className="p-6">
          <p className="text-muted">
            Accès réservé aux profils autorisés à administrer les
            établissements.
          </p>
        </Card>
      )}

      {section === "categories" && canManageCategories && <CatalogueSettings />}
      {section === "categories" && !canManageCategories && (
        <Card className="p-6">
          <p className="text-muted">
            Accès réservé aux profils autorisés à gérer le catalogue.
          </p>
        </Card>
      )}

      {section === "modules" && canManageModules && (
        <ModuleManager
          modules={modules}
          loading={loadingModules}
          onToggle={toggleModule}
          actionPending={activate.isPending || deactivate.isPending}
        />
      )}

      {section === "modules" && !canManageModules && (
        <Card className="p-6"><p className="text-muted">Accès réservé au superadministrateur.</p></Card>
      )}

      {section === "users" && !canManageUsers && (
        <Card className="p-6">
          <p className="text-muted">
            Accès réservé aux profils autorisés à gérer les utilisateurs.
          </p>
        </Card>
      )}

      {section === "users" && canManageUsers && (
        <div className="space-y-8">
          {/* Création d'un compte : masquée par défaut — la liste des comptes
              est l'écran d'entrée, le formulaire s'ouvre via « Nouvel utilisateur ». */}
          {showCreateForm && (
            <Card className="p-6">
              <h2 className="mb-1 flex items-center gap-2 text-title font-semibold">
                <UserRound className="h-5 w-5 text-info" />
                Nouvel utilisateur
              </h2>
              <p className="mb-4 text-body text-muted">
                Crée un compte avec un niveau d'autorisation précis (rôle).
              </p>

              <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
                <div>
                  <label htmlFor="settings-settings-screen-16" className="mb-1 block text-body font-medium text-muted">Email</label>
                  <Input id="settings-settings-screen-16"
                    type="email"
                    value={form.email}
                    onChange={(e) => setForm({ ...form, email: e.target.value })}
                    placeholder="prenom.nom@entreprise.com"
                  />
                </div>
                <div>
                  <label htmlFor="settings-settings-screen-17" className="mb-1 block text-body font-medium text-muted">Mot de passe (min. 8 car.)</label>
                  <Input id="settings-settings-screen-17"
                    type="password"
                    value={form.password}
                    onChange={(e) => setForm({ ...form, password: e.target.value })}
                    placeholder="••••••••"
                  />
                </div>
                <div>
                  <label htmlFor="settings-settings-screen-18" className="mb-1 block text-body font-medium text-muted">Prénom</label>
                  <Input id="settings-settings-screen-18"
                    value={form.first_name}
                    onChange={(e) => setForm({ ...form, first_name: e.target.value })}
                    placeholder="Jean"
                  />
                </div>
                <div>
                  <label htmlFor="settings-settings-screen-19" className="mb-1 block text-body font-medium text-muted">Nom</label>
                  <Input id="settings-settings-screen-19"
                    value={form.last_name}
                    onChange={(e) => setForm({ ...form, last_name: e.target.value })}
                    placeholder="Dupont"
                  />
                </div>
                <div>
                  <label htmlFor="settings-settings-screen-20" className="mb-1 block text-body font-medium text-muted">Entreprise</label>
                  <select id="settings-settings-screen-20"
                    value={form.company_id || ""}
                    onChange={(e) => setForm({ ...form, company_id: Number(e.target.value) })}
                    className="h-10 w-full rounded-control border border-line bg-surface px-3 py-2 text-body"
                  >
                    <option value="">— Sélectionner —</option>
                    {companies.map((c) => (
                      <option key={c.id} value={c.id}>{c.name} ({c.code})</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-body font-medium text-muted">
                    Niveau d'autorisation (rôles)
                  </label>
                  <RoleMultiSelect
                    roles={roles}
                    value={form.role_ids}
                    onChange={(role_ids) => setForm({ ...form, role_ids })}
                  />
                </div>
              </div>

              {error && <p className="mt-3 text-body text-danger">{error}</p>}

              <div className="mt-4 flex items-center gap-3">
                <Button
                  onClick={() => createUser.mutateAsync().catch((e) => setError(e.message))}
                  disabled={createUser.isPending}
                >
                  {createUser.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
                  Créer le compte
                </Button>
                <Button variant="ghost" onClick={() => setShowCreateForm(false)}>
                  Annuler
                </Button>
              </div>
            </Card>
          )}

          {/* Liste des comptes */}
          <Card className="p-6">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <h2 className="flex items-center gap-2 text-title font-semibold">
                <Users className="h-5 w-5 text-info" />
                Comptes existants
              </h2>
              {canCreateUsers && !showCreateForm && (
                <Button size="sm" onClick={() => setShowCreateForm(true)}>
                  <Plus className="mr-1 h-4 w-4" /> Nouvel utilisateur
                </Button>
              )}
            </div>
            {createMsg && (
              <p className="mb-3 rounded-control bg-success-soft px-3 py-2 text-body text-success">
                {createMsg}
              </p>
            )}
            {loadingUsers ? (
              <p className="flex items-center gap-2 text-muted">
                <Loader2 className="h-4 w-4 animate-spin" /> Chargement...
              </p>
            ) : users.length === 0 ? (
              <p className="text-muted">Aucun utilisateur.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-body">
                  <thead>
                    <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
                      <th className="px-3 py-2">Nom</th>
                      <th className="px-3 py-2">Email</th>
                      <th className="px-3 py-2">Statut</th>
                      <th className="px-3 py-2">Droits</th>
                      <th className="px-3 py-2 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {users.map((u) => (
                      <tr key={u.id} className="border-b border-line">
                        <td className="px-3 py-2 font-medium text-ink">
                          {u.first_name} {u.last_name}
                        </td>
                        <td className="px-3 py-2 text-muted">{u.email}</td>
                        <td className="px-3 py-2">
                          <span className={`inline-flex rounded-full px-2 py-0.5 text-small font-medium ${u.is_active ? "bg-success-soft text-success" : "bg-subtle text-muted"}`}>
                            {u.is_active ? "Actif" : "Inactif"}
                          </span>
                        </td>
                        <td className="px-3 py-2">{roleChipsForUser(u)}</td>
                        <td className="px-3 py-2">
                          <div className="flex items-center justify-end gap-1">
                            {canEditUsers && (
                              <button
                                type="button"
                                title={`Modifier ${u.email}`}
                                onClick={() => void openEdit(u)}
                                className="rounded p-1.5 text-muted transition hover:bg-info-soft hover:text-info"
                              >
                                <Pencil className="h-4 w-4" />
                              </button>
                            )}
                            {canEditUsers && !u.is_superuser && u.id !== currentUser?.id && (
                              <button
                                type="button"
                                title={u.is_active ? `Désactiver ${u.email}` : `Activer ${u.email}`}
                                disabled={toggleUserActive.isPending}
                                onClick={() => void handleToggleActive(u)}
                                className={`rounded p-1.5 transition hover:bg-warning-soft ${
                                  u.is_active
                                    ? "text-muted hover:text-warning"
                                    : "text-success hover:bg-success-soft"
                                }`}
                              >
                                {u.is_active ? (
                                  <PowerOff className="h-4 w-4" />
                                ) : (
                                  <Power className="h-4 w-4" />
                                )}
                              </button>
                            )}
                            {canDeleteUsers && !u.is_superuser && u.id !== currentUser?.id && (
                              <button
                                type="button"
                                title={`Supprimer ${u.email}`}
                                disabled={deleteUser.isPending}
                                onClick={() => void handleDelete(u)}
                                className="rounded p-1.5 text-muted transition hover:bg-danger-soft hover:text-danger"
                              >
                                <Trash2 className="h-4 w-4" />
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          {/* Modale d'édition d'un utilisateur */}
          {editingUser && (
            <div
              className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
              onClick={() => setEditingUser(null)}
            >
              <div
                className="w-full max-w-lg rounded-card bg-surface p-6 shadow-xl"
                onClick={(e) => e.stopPropagation()}
              >
                <div className="mb-4 flex items-center justify-between">
                  <h3 className="flex items-center gap-2 text-title font-semibold">
                    <Pencil className="h-5 w-5 text-info" />
                    Modifier {editingUser.first_name} {editingUser.last_name}
                  </h3>
                  <button
                    type="button"
                    onClick={() => setEditingUser(null)}
                    className="rounded p-1 text-faint hover:bg-subtle hover:text-muted"
                  >
                    <X className="h-5 w-5" />
                  </button>
                </div>

                <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
                  <div>
                    <label htmlFor="settings-settings-screen-21" className="mb-1 block text-body font-medium text-muted">Email</label>
                    <Input id="settings-settings-screen-21"
                      type="email"
                      value={editForm.email}
                      onChange={(e) => setEditForm({ ...editForm, email: e.target.value })}
                    />
                  </div>
                  <div>
                    <label htmlFor="settings-settings-screen-22" className="mb-1 block text-body font-medium text-muted">Téléphone</label>
                    <Input id="settings-settings-screen-22"
                      value={editForm.phone}
                      onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })}
                      placeholder="Optionnel"
                    />
                  </div>
                  <div>
                    <label htmlFor="settings-settings-screen-23" className="mb-1 block text-body font-medium text-muted">Prénom</label>
                    <Input id="settings-settings-screen-23"
                      value={editForm.first_name}
                      onChange={(e) => setEditForm({ ...editForm, first_name: e.target.value })}
                    />
                  </div>
                  <div>
                    <label htmlFor="settings-settings-screen-24" className="mb-1 block text-body font-medium text-muted">Nom</label>
                    <Input id="settings-settings-screen-24"
                      value={editForm.last_name}
                      onChange={(e) => setEditForm({ ...editForm, last_name: e.target.value })}
                    />
                  </div>
                  <div>
                    <label htmlFor="settings-settings-screen-25" className="mb-1 block text-body font-medium text-muted">
                      Nouveau mot de passe (optionnel)
                    </label>
                    <Input id="settings-settings-screen-25"
                      type="password"
                      value={editForm.password}
                      onChange={(e) => setEditForm({ ...editForm, password: e.target.value })}
                      placeholder="Laisser vide pour conserver"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-body font-medium text-muted">
                      Niveau d'autorisation (rôles)
                    </label>
                    <RoleMultiSelect
                      roles={roles}
                      value={editForm.role_ids}
                      onChange={(role_ids) => setEditForm({ ...editForm, role_ids })}
                    />
                  </div>
                </div>

                {editError && <p className="mt-3 text-body text-danger">{editError}</p>}

                <div className="mt-5 flex justify-end gap-3">
                  <Button variant="outline" onClick={() => setEditingUser(null)}>
                    Annuler
                  </Button>
                  <Button
                    onClick={() =>
                      updateUser
                        .mutateAsync()
                        .then(() => queryClient.invalidateQueries({ queryKey: USERS_KEY }))
                        .catch((e) => setEditError(e.message))
                    }
                    disabled={updateUser.isPending}
                  >
                    {updateUser.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
                    Enregistrer
                  </Button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/**
 * Sélecteur de rôles replié : n'affiche que les rôles retenus (badges) et
 * n'ouvre la liste complète qu'au clic — contrairement à un `<select multiple>`
 * qui déroule tous les rôles d'un coup.
 */
function RoleMultiSelect({
  roles,
  value,
  onChange,
}: {
  roles: RoleLite[];
  value: number[];
  onChange: (roleIds: number[]) => void;
}) {
  const [open, setOpen] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);
  const selected = roles.filter((r) => value.includes(r.id));

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node))
        setOpen(false);
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  const toggle = (id: number) =>
    onChange(value.includes(id) ? value.filter((v) => v !== id) : [...value, id]);

  return (
    <div className="relative" ref={boxRef}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex min-h-[2.5rem] w-full items-center justify-between gap-2 rounded-control border border-line bg-surface px-3 py-2 text-left text-body"
      >
        <span className="flex flex-wrap items-center gap-1">
          {selected.length === 0 ? (
            <span className="text-faint">— Sélectionner un ou plusieurs rôles —</span>
          ) : (
            selected.map((r) => (
              <span
                key={r.id}
                className="inline-flex items-center gap-1 rounded-full bg-info-soft px-2 py-0.5 text-small font-medium text-info"
              >
                {r.name}
                <span className="font-normal text-info">{r.code}</span>
              </span>
            ))
          )}
        </span>
        <ChevronDown className="h-4 w-4 shrink-0 text-muted" />
      </button>

      {open && (
        <div className="absolute z-20 mt-1 max-h-60 w-full overflow-auto rounded-control border border-line bg-surface py-1 shadow-lg">
          {roles.length === 0 && (
            <p className="px-3 py-2 text-body text-muted">Aucun rôle disponible.</p>
          )}
          {roles.map((r) => {
            const checked = value.includes(r.id);
            return (
              <button
                key={r.id}
                type="button"
                onClick={() => toggle(r.id)}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-body hover:bg-subtle"
              >
                <span
                  className={`flex h-4 w-4 items-center justify-center rounded border ${
                    checked ? "border-primary bg-primary" : "border-line"
                  }`}
                >
                  {checked && <Check className="h-3 w-3 text-white" />}
                </span>
                <span className="font-medium text-ink">{r.name}</span>
                <span className="text-small text-muted">{r.code}</span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

function ModuleManager({
  modules,
  loading,
  onToggle,
  actionPending,
}: {
  modules: ModuleInfo[];
  loading: boolean;
  onToggle: (m: ModuleInfo) => void;
  actionPending: boolean;
}) {
  return (
    <Card className="p-6">
      <h2 className="mb-4 flex items-center gap-2 text-title font-semibold">
        <Boxes className="h-5 w-5 text-info" />
        Gestion des modules
      </h2>
      <p className="mb-4 text-body text-muted">
        Activez ou désactivez les modules métier. Le module Core est toujours actif.
      </p>

      {loading ? (
        <p className="flex items-center gap-2 text-muted">
          <Loader2 className="h-4 w-4 animate-spin" /> Chargement des modules...
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-body">
            <thead>
              <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
                <th className="px-3 py-2">Module</th>
                <th className="px-3 py-2">Version</th>
                <th className="px-3 py-2">Statut</th>
                <th className="px-3 py-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody>
              {modules.map((m) => {
                const isCore = m.name === "core";
                const active = m.status === "active";
                return (
                  <tr key={m.name} className="border-b border-line">
                    <td className="px-3 py-2 font-medium text-ink">
                      {moduleName(m.name)}
                      {isCore && (
                        <span className="ml-2 rounded-full bg-subtle px-2 py-0.5 text-small text-muted">Core</span>
                      )}
                    </td>
                    <td className="px-3 py-2 text-muted">{m.version}</td>
                    <td className="px-3 py-2">
                      <span className={`inline-flex rounded-full px-2 py-0.5 text-small font-medium ${active ? "bg-success-soft text-success" : "bg-danger-soft text-danger"}`}>
                        {active ? "Actif" : m.status === "installed" ? "Installé" : "Inactif"}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right">
                      <Button
                        variant={active ? "outline" : "default"}
                        size="sm"
                        disabled={isCore || actionPending}
                        onClick={() => onToggle(m)}
                      >
                        {active ? (
                          <>
                            <PowerOff className="mr-1 h-4 w-4" /> Désactiver
                          </>
                        ) : (
                          <>
                            <Power className="mr-1 h-4 w-4" /> Activer
                          </>
                        )}
                      </Button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
