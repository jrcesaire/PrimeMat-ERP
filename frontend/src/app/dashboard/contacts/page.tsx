/**
 * Page Contacts — clients, fournisseurs et autres tiers.
 *
 * « Ajouter un tiers » et « Modifier » ouvrent le même écran ; `/contacts/new`
 * et `/contacts/new?id=` y mènent directement.
 *
 * Deux lectures complémentaires (lot L1-bis) :
 * - **cartes** : parcours rapide d'une fiche à l'autre, comportement historique ;
 * - **tableau** : comparaison, tri et recherche côté serveur (lot L7).
 * Le choix est mémorisé par ressource (`primat.view.contacts`).
 */
"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { Archive, ArchiveRestore, Mail, Pencil, Phone, Plus, Trash2, Undo2, Upload, Users } from "lucide-react";
import { PartnerFormScreen } from "@/components/crm/partner-form-screen";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { EntityTable, type EntityColumn } from "@/components/ui/entity-table";
import { Switch } from "@/components/ui/switch";
import { ViewSwitcher } from "@/components/ui/view-switcher";
import { ImportScreen } from "@/components/shared/import-screen";
import { ExportButton } from "@/components/shared/export-button";
import { RowActions, type RowAction } from "@/components/shared/row-actions";
import { SocleBadge } from "@/components/shared/socle-badge";
import { useConfirm } from "@/components/ui/confirm";
import { usePermission } from "@/hooks/useAuth";
import {
  CRM_KEYS,
  useArchivePartner,
  useDeletePartner,
  usePartner,
  usePartners,
  usePartnersPage,
  useRestorePartnerOverride,
} from "@/hooks/useCRM";
import { canRestoreGroupVersion } from "@/lib/socle";
import { useRecordRemoval } from "@/hooks/useRecordRemoval";
import { useViewPreference } from "@/hooks/useViewPreference";
import { isArchived } from "@/lib/archive";
import { handleApiError } from "@/lib/api/client";
import { NO_SORT, type SortState } from "@/lib/table";
import type { Partner } from "@/lib/types";
import { cn, lastRouteSegment } from "@/lib/utils";

/** Filtre de rôle du module Contacts (sous-routes « Clients » / « Fournisseurs »). */
export type ContactsRole = "all" | "client" | "supplier" | "other";

/** Sous-route → filtre : /dashboard/contacts/clients ouvre les clients. */
function roleFromPath(pathname: string | null): ContactsRole {
  const segment = lastRouteSegment(pathname);
  if (segment === "clients") return "client";
  if (segment === "fournisseurs") return "supplier";
  return "all";
}

/** Libellé et couleur d'un rôle, partagés par les cartes et le tableau. */
function roleBadge({ role, other_type }: Partner): { label: string; tone: string } {
  if (role === "other") {
    return { label: other_type || "Autre tiers", tone: "bg-info-soft text-info" };
  }
  if (role === "supplier") {
    return { label: "Fournisseur", tone: "bg-warning-soft text-warning" };
  }
  if (role === "both") {
    return { label: "Client + Fourn.", tone: "bg-primary-soft text-primary" };
  }
  return { label: "Client", tone: "bg-success-soft text-success" };
}

/** Pastille de rôle, réutilisée dans les deux modes d'affichage. */
function RoleChip({ partner }: { partner: Partner }) {
  const badge = roleBadge(partner);
  return (
    <span
      className={cn(
        "inline-flex rounded-chip px-2 py-0.5 text-micro font-medium",
        badge.tone,
      )}
    >
      {badge.label}
    </span>
  );
}

/** Comptes auxiliaires attribués au tiers. */
function accountsOf(partner: Partner): string[] {
  return [
    partner.customer_account,
    partner.supplier_account,
    partner.other_account,
  ].filter((account): account is string => Boolean(account));
}

/** Taille de page du tableau (identique aux autres listes paginées). */
const PAGE_SIZE = 20;

export default function ContactsPage() {
  const router = useRouter();
  const pathname = usePathname();
  const [role, setRole] = useState<ContactsRole>(roleFromPath(pathname));
  const [importOpen, setImportOpen] = useState(false);
  const [adding, setAdding] = useState(false);
  const [editedId, setEditedId] = useState<number | null>(null);
  // Adresse directe : /contacts/new ajoute, /contacts/new?id=12 modifie.
  const onNewRoute = lastRouteSegment(pathname) === "new";
  useEffect(() => {
    if (!onNewRoute) return;
    const id = Number(new URLSearchParams(window.location.search).get("id")) || null;
    setEditedId(id);
    setAdding(!id);
  }, [onNewRoute]);
  const { data: edited } = usePartner(editedId ?? 0);

  const closeForm = () => {
    setAdding(false);
    setEditedId(null);
    if (onNewRoute) router.replace("/dashboard/contacts");
  };
  const [view, setView] = useViewPreference("contacts");

  // Recherche et tri du tableau — le serveur fait le travail (lot L7)
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [sort, setSort] = useState<SortState>(NO_SORT);
  const [page, setPage] = useState(1);

  const roleParam = role === "all" ? undefined : role;

  // Cartes : liste complète (comportement historique, aucune régression)
  const { data: allPartners = [], isLoading } = usePartners(roleParam);
  const [showArchived, setShowArchived] = useState(false);
  const partners = allPartners.filter((partner) => isArchived(partner) === showArchived);

  // Tableau : page serveur, tri et recherche délégués à l'API
  const { data: partnerPage, isLoading: isLoadingPage } = usePartnersPage({
    page,
    pageSize: PAGE_SIZE,
    role: roleParam,
    search: debouncedSearch,
    archived: showArchived,
    sort: sort.key,
    order: sort.direction,
    enabled: view === "table",
  });

  // Recherche différée (300 ms) + retour à la première page
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    setPage(1);
  }, [sort.key, sort.direction, role, showArchived]);

  const rows = partnerPage?.items ?? [];
  const total = partnerPage?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));

  // Actions de liste (modifier / supprimer) — mêmes règles que le reste de l'app.
  const confirm = useConfirm();
  const removal = useRecordRemoval();
  const can = usePermission();
  const canCreate = can("partner:create");
  const canEdit = can("partner:edit");
  const canDelete = can("partner:delete");
  const deletePartner = useDeletePartner();
  const archivePartner = useArchivePartner();
  const restorePartner = useRestorePartnerOverride();

  /**
   * « Rétablir la version groupe » (D-06) : la personnalisation de cet
   * établissement est supprimée, la fiche partagée redevient visible.
   */
  const handleRestore = async (partner: Partner) => {
    const { confirmed } = await confirm({
      title: `Rétablir la version groupe de « ${partner.name} » ?`,
      description:
        "Votre personnalisation sera définitivement supprimée : la fiche du " +
        "groupe redevient celle que voit cet établissement. Les autres sites " +
        "ne sont pas concernés.",
      confirmLabel: "Rétablir",
      cancelLabel: "Annuler",
      tone: "warning",
    });
    if (!confirmed) return;
    try {
      await restorePartner.mutateAsync(partner.id);
    } catch (error: unknown) {
      const { message } = handleApiError(error);
      await confirm({
        title: "Rétablissement impossible",
        description: message,
        confirmLabel: "Fermer",
        hideCancelButton: true,
        tone: "warning",
      });
    }
  };

  const handleDelete = (partner: Partner) =>
    removal.remove({
      name: partner.name,
      consequence: "La fiche et ses contacts seront définitivement supprimés.",
      remove: () => deletePartner.mutateAsync(partner.id),
      archive: () => archivePartner.mutateAsync({ id: partner.id, archived: true }),
    });

  /** Menu d'actions partagé par les cartes et le tableau. */
  const actionsFor = (partner: Partner): RowAction[] => [
    {
      key: "edit",
      label: "Modifier",
      icon: <Pencil className="h-4 w-4" />,
      hidden: !canEdit,
      onSelect: () => setEditedId(partner.id),
    },
    {
      // D-06 : uniquement sur une fiche personnalisée par l'établissement.
      key: "restore",
      label: "Rétablir la version groupe",
      icon: <Undo2 className="h-4 w-4" />,
      hidden: !canEdit || !canRestoreGroupVersion(partner),
      onSelect: () => void handleRestore(partner),
    },
    {
      key: "archive",
      label: "Archiver",
      icon: <Archive className="h-4 w-4" />,
      separatorBefore: true,
      hidden: !canDelete || isArchived(partner),
      onSelect: () =>
        void removal.archive(partner.name, () =>
          archivePartner.mutateAsync({ id: partner.id, archived: true }),
        ),
    },
    {
      key: "unarchive",
      label: "Désarchiver",
      icon: <ArchiveRestore className="h-4 w-4" />,
      separatorBefore: true,
      hidden: !canDelete || !isArchived(partner),
      onSelect: () =>
        void removal.restore(() => archivePartner.mutateAsync({ id: partner.id, archived: false })),
    },
    {
      key: "delete",
      label: "Supprimer",
      icon: <Trash2 className="h-4 w-4" />,
      danger: true,
      hidden: !canDelete,
      onSelect: () => void handleDelete(partner),
    },
  ];

  const columns: EntityColumn<Partner>[] = [
    {
      key: "name",
      header: "Contact",
      sortable: true,
      render: (partner) => (
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary-soft text-tiny font-semibold uppercase text-primary">
            {partner.name.slice(0, 2)}
          </span>
          <span className="min-w-0">
            <span className="block truncate text-body font-medium text-ink">
              {partner.name}
            </span>
            {partner.code && (
              <span className="block truncate text-tiny text-faint">{partner.code}</span>
            )}
          </span>
          <SocleBadge row={partner} />
        </div>
      ),
    },
    {
      key: "role",
      header: "Rôle",
      sortable: true,
      render: (partner) => <RoleChip partner={partner} />,
    },
    {
      key: "account",
      header: "Compte auxiliaire",
      render: (partner) => (
        <span className="tabular-nums">
          {accountsOf(partner).join(" · ") || "—"}
        </span>
      ),
    },
    { key: "phone", header: "Téléphone", render: (partner) => partner.phone || "—" },
    { key: "email", header: "E-mail", render: (partner) => partner.email || "—" },
    {
      key: "city",
      header: "Ville",
      render: (partner) => partner.addresses?.[0]?.city ?? "—",
    },
  ];

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-page font-semibold leading-tight text-ink">Contacts</h1>
          <p className="text-body text-muted">Clients, fournisseurs et autres tiers</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-2 text-small text-muted">
            <Switch
              checked={showArchived}
              onCheckedChange={setShowArchived}
              label="Afficher les fiches archivées"
            />
            Archivés
          </label>
          <ViewSwitcher value={view} onChange={setView} />
          <ExportButton
            endpoint="/crm/partners/export"
            fallbackName="contacts"
            params={role === "all" ? undefined : { role }}
          />
          <Button
            variant="outline"
            className="flex items-center gap-2"
            onClick={() => setImportOpen(true)}
          >
            <Upload className="h-4 w-4" />
            Importer
          </Button>
          {canCreate && (
            <Button onClick={() => setAdding(true)}>
              <Plus className="h-4 w-4" />
              Ajouter un tiers
            </Button>
          )}
        </div>
      </div>

      <PartnerFormScreen
        open={adding || Boolean(editedId && edited)}
        onOpenChange={(open) => !open && closeForm()}
        routed={onNewRoute}
        partner={editedId ? edited ?? null : null}
        defaultKind={role === "all" ? "client" : role}
      />

      <ImportScreen
        open={importOpen}
        onClose={() => setImportOpen(false)}
        endpoint="/crm/partners/import"
        title="Importer des contacts"
        columnsHint="nom, code, role (client/fournisseur/autre), telephone, email, ville, adresse, type_entite (particulier/entreprise), ncc, limite_credit, delai_paiement, compte_client (ex. 4111001), compte_fournisseur (ex. 4011001), type_tiers (ex. Associé) et compte_autre (ex. 4711001) pour un autre tiers"
        invalidateKeys={[CRM_KEYS.partners]}
      />

      {/* Filtres */}
      <div className="flex gap-4 border-b border-line">
        {[
          { key: "all", label: "Tous" },
          { key: "client", label: "Clients" },
          { key: "supplier", label: "Fournisseurs" },
          { key: "other", label: "Autres tiers" },
        ].map((tab) => (
          <button
            key={tab.key}
            onClick={() => setRole(tab.key as ContactsRole)}
            className={`border-b-2 px-4 pb-2 text-body font-medium ${
              role === tab.key
                ? "border-primary text-primary"
                : "border-transparent text-muted hover:text-muted"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>


      {view === "table" ? (
        <EntityTable
          columns={columns}
          rows={rows}
          rowKey={(partner) => partner.id}
          loading={isLoadingPage}
          emptyLabel="Aucun contact ne correspond à cette recherche."
          onRowClick={(partner) => setEditedId(partner.id)}
          rowActions={(partner) => (
            <RowActions
              label={`Actions pour ${partner.name}`}
              actions={actionsFor(partner)}
            />
          )}
          sort={sort}
          onSortChange={setSort}
          search={search}
          onSearchChange={setSearch}
          searchPlaceholder="Rechercher un nom, un téléphone, un e-mail…"
          page={page}
          pageCount={pageCount}
          total={total}
          onPageChange={setPage}
        />
      ) : isLoading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {Array.from({ length: 8 }).map((_, index) => (
            <div key={index} className="h-[176px] animate-pulse rounded-card bg-subtle" />
          ))}
        </div>
      ) : partners.length === 0 && showArchived ? (
        <EmptyState
          icon={Archive}
          title="Aucun contact archivé"
          className="rounded-card border border-line bg-surface"
        />
      ) : partners.length === 0 ? (
        <EmptyState
          icon={Users}
          title="Aucun contact"
          description="Ajoutez un client, un fournisseur ou un autre tiers pour le voir apparaître ici."
          className="rounded-card border border-line bg-surface"
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {partners.map((partner) => (
            <div key={partner.id} className="relative">
              {/* Actions rapides : modifier / supprimer, sans quitter la liste */}
              <div className="absolute right-1.5 top-1.5 z-10">
                <RowActions
                  label={`Actions pour ${partner.name}`}
                  actions={actionsFor(partner)}
                />
              </div>
              <button
                type="button"
                onClick={() => setEditedId(partner.id)}
                className="flex h-full w-full flex-col gap-3 rounded-card border border-line bg-surface p-4 text-left transition-colors hover:border-primary/40"
              >
                <div className="flex items-center gap-3 pr-9">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-primary-soft text-body font-semibold uppercase text-primary">
                  {partner.name.slice(0, 2)}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-body font-semibold text-ink">
                    {partner.name}
                  </p>
                  <span className="mt-0.5 flex flex-wrap items-center gap-1.5">
                    <RoleChip partner={partner} />
                    {accountsOf(partner).map((account) => (
                        <span
                          key={account}
                          title="Compte auxiliaire"
                          className="rounded-chip bg-subtle px-1.5 py-0.5 text-tiny font-medium tabular-nums text-muted"
                        >
                          {account}
                        </span>
                      ))}
                    <SocleBadge row={partner} />
                  </span>
                </div>
              </div>

              <div className="space-y-1 border-t border-line pt-3 text-small text-muted">
                <p className="flex items-center gap-2 truncate">
                  <Phone className="h-3.5 w-3.5 shrink-0 text-faint" />
                  {partner.phone || "-"}
                </p>
                <p className="flex items-center gap-2 truncate">
                  <Mail className="h-3.5 w-3.5 shrink-0 text-faint" />
                  {partner.email || "-"}
                </p>
                <p className="flex items-center gap-2 truncate">
                  <Users className="h-3.5 w-3.5 shrink-0 text-faint" />
                  {partner.addresses?.[0]?.city ?? "-"}
                </p>
              </div>
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

