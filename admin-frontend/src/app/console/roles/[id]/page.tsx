/**
 * Console — fiche d'un rôle.
 *
 * La matrice est **la** raison d'être de l'écran. Trois cas :
 * - rôle personnalisé → tout est modifiable et l'enregistrement passe par `PUT`
 *   (correctif C-2 : les permissions sont réellement écrites) ;
 * - rôle système → lecture seule, avec une explication et la duplication comme
 *   seule issue (Q-09) ;
 * - rôle porté par des comptes → suppression refusée, la raison est écrite.
 */
"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, Copy, Lock, Trash2 } from "lucide-react";

import { PageHeader } from "@/components/console/page-header";
import { PermissionMatrix } from "@/components/roles/permission-matrix";
import { RolePreview } from "@/components/roles/role-preview";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorAlert } from "@/components/ui/error-alert";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Modal } from "@/components/ui/modal";
import { LoadingBlock } from "@/components/ui/skeleton";
import {
  useDeleteRole,
  useDuplicateRole,
  usePermissionCatalog,
  useRoleAdmin,
  useUpdateRole,
} from "@/hooks/useRolesAdmin";
import { handleApiError } from "@/lib/api/client";
import { buildMatrix, selectionCount } from "@/lib/permissions";
import { formatCount } from "@/lib/format";

export default function RoleDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const roleId = Number(params?.id);
  const numericId = Number.isFinite(roleId) ? roleId : null;

  const role = useRoleAdmin(numericId);
  const catalog = usePermissionCatalog();
  const update = useUpdateRole(numericId ?? 0);
  const duplicate = useDuplicateRole();
  const remove = useDeleteRole();

  const [selected, setSelected] = useState<number[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [feedback, setFeedback] = useState<{ tone: "ok" | "ko"; text: string } | null>(
    null,
  );

  const [duplicateOpen, setDuplicateOpen] = useState(false);
  const [duplicateName, setDuplicateName] = useState("");
  const [duplicateCode, setDuplicateCode] = useState("");

  const [deleteOpen, setDeleteOpen] = useState(false);

  useEffect(() => {
    if (!role.data) return;
    setSelected(role.data.permissions.map((permission) => permission.id));
    setName(role.data.name);
    setDescription(role.data.description ?? "");
  }, [role.data]);

  const items = useMemo(() => catalog.data ?? [], [catalog.data]);
  const matrix = useMemo(() => buildMatrix(items), [items]);

  const selectedCodes = useMemo(() => {
    const codes = new Map<number, string>();
    for (const item of items) codes.set(item.id, `${item.resource}:${item.action}`);
    return new Set(
      selected
        .map((id) => codes.get(id))
        .filter((value): value is string => Boolean(value)),
    );
  }, [selected, items]);

  if (role.isLoading) {
    return (
      <>
        <PageHeader title="Rôle" />
        <LoadingBlock label="Chargement du rôle…" />
      </>
    );
  }

  if (role.isError || !role.data) {
    return (
      <>
        <PageHeader title="Rôle" />
        <ErrorAlert
          message={handleApiError(role.error).message}
          onRetry={() => void role.refetch()}
        />
      </>
    );
  }

  const current = role.data;
  const isSystem = current.is_system;
  const locked = isSystem;
  const counts = selectionCount(matrix, new Set(selected));
  const initialCodes = new Set(
    current.permissions.map((permission) => `${permission.resource}:${permission.action}`),
  );
  const permissionsDirty =
    [...selectedCodes].sort().join("|") !== [...initialCodes].sort().join("|");
  const identityDirty =
    name !== current.name || description !== (current.description ?? "");
  const dirty = permissionsDirty || identityDirty;

  return (
    <>
      <PageHeader
        title={current.name}
        description={current.description ?? `Code : ${current.code}`}
        meta={`${formatCount(counts.selected)} permission(s) · ${formatCount(current.user_count)} compte(s)`}
        actions={
          <Link
            href="/console/roles"
            className="inline-flex h-10 items-center gap-2 rounded-control border border-line bg-surface px-3 text-body text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Liste des rôles
          </Link>
        }
      />

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <span className="tabular-nums text-small text-faint">{current.code}</span>
        {isSystem ? (
          <Badge variant="secondary">Rôle système</Badge>
        ) : (
          <Badge variant="info">Personnalisé</Badge>
        )}
        {!current.is_active && <Badge variant="warning">Inactif</Badge>}
        {current.user_count > 0 && (
          <Badge variant="outline">Porté par {current.user_count} compte(s)</Badge>
        )}
      </div>

      {locked && (
        <div className="mb-4 flex items-start gap-2 rounded-card border border-line bg-subtle px-4 py-3">
          <Lock className="mt-0.5 h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
          <p className="text-body text-muted">
            Un rôle système ne se modifie pas : l&apos;API et le référentiel en
            dépendent. Pour l&apos;adapter, dupliquez-le — la copie sera
            entièrement modifiable.
          </p>
        </div>
      )}

      <div aria-live="polite" className="mb-3 min-h-[20px]">
        {feedback && (
          <p
            className={
              feedback.tone === "ok"
                ? "text-body text-success"
                : "text-body text-danger"
            }
          >
            {feedback.text}
          </p>
        )}
      </div>

      <Card className="mb-4 max-w-[720px]">
        <CardHeader>
          <CardTitle>Identité</CardTitle>
        </CardHeader>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="role-name">Nom</Label>
            <Input
              id="role-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              disabled={locked}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="role-description">Description</Label>
            <Input
              id="role-description"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              disabled={locked}
            />
          </div>
        </div>
      </Card>

      {catalog.isError ? (
        <ErrorAlert
          message={handleApiError(catalog.error).message}
          onRetry={() => void catalog.refetch()}
        />
      ) : catalog.isLoading ? (
        <LoadingBlock label="Chargement du référentiel de permissions…" />
      ) : (
        <PermissionMatrix
          matrix={matrix}
          selected={new Set(selected)}
          onChange={setSelected}
          disabled={locked || update.isPending}
        />
      )}

      <Card className="mt-4">
        <CardHeader>
          <CardTitle>Ce que ce rôle ouvre</CardTitle>
        </CardHeader>
        <RolePreview codes={selectedCodes} />
      </Card>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        {!locked && (
          <Button
            onClick={() => {
              setFeedback(null);
              update.mutate(
                {
                  name: name.trim(),
                  description: description.trim() || null,
                  permission_ids: selected,
                },
                {
                  onSuccess: () =>
                    setFeedback({ tone: "ok", text: "Rôle enregistré." }),
                  onError: (err) =>
                    setFeedback({ tone: "ko", text: handleApiError(err).message }),
                },
              );
            }}
            disabled={!dirty}
            loading={update.isPending}
          >
            Enregistrer
          </Button>
        )}

        <Button
          variant="outline"
          onClick={() => {
            setDuplicateName(`${current.name} (copie)`);
            setDuplicateCode(`${current.code}_copie`);
            setDuplicateOpen(true);
          }}
        >
          <Copy className="h-4 w-4" aria-hidden="true" />
          Dupliquer
        </Button>

        {!locked && current.user_count === 0 && (
          <Button variant="destructive" onClick={() => setDeleteOpen(true)}>
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            Supprimer
          </Button>
        )}

        {!locked && current.user_count > 0 && (
          <span className="text-small text-muted">
            Suppression impossible : {current.user_count} compte(s) portent ce rôle.
          </span>
        )}

        {dirty && (
          <span className="text-small text-warning">Modifications non enregistrées</span>
        )}
      </div>

      <Modal
        open={duplicateOpen}
        onClose={() => setDuplicateOpen(false)}
        title="Dupliquer ce rôle"
        description={`Une copie de « ${current.name} » sera créée avec les permissions enregistrées, puis modifiable.`}
        footer={
          <>
            <Button variant="outline" onClick={() => setDuplicateOpen(false)}>
              Annuler
            </Button>
            <Button
              loading={duplicate.isPending}
              onClick={() =>
                duplicate.mutate(
                  {
                    roleId: current.id,
                    name: duplicateName.trim(),
                    code: duplicateCode.trim(),
                  },
                  {
                    onSuccess: (created) => {
                      setDuplicateOpen(false);
                      router.push(`/console/roles/${created.id}`);
                    },
                    onError: (err) => {
                      setDuplicateOpen(false);
                      setFeedback({ tone: "ko", text: handleApiError(err).message });
                    },
                  },
                )
              }
            >
              Dupliquer
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="dup-name">Nom</Label>
            <Input
              id="dup-name"
              value={duplicateName}
              onChange={(event) => setDuplicateName(event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="dup-code">Code</Label>
            <Input
              id="dup-code"
              value={duplicateCode}
              onChange={(event) => setDuplicateCode(event.target.value)}
              spellCheck={false}
            />
          </div>
          <p className="text-small text-muted">
            La copie reprend les permissions enregistrées, pas les modifications
            non sauvegardées de cet écran.
          </p>
        </div>
      </Modal>

      <Modal
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        tone="danger"
        title="Supprimer ce rôle ?"
        description={`« ${current.name} » sera définitivement supprimé. Aucun compte ne le porte actuellement.`}
        footer={
          <>
            <Button variant="outline" onClick={() => setDeleteOpen(false)}>
              Annuler
            </Button>
            <Button
              variant="destructive"
              loading={remove.isPending}
              onClick={() =>
                remove.mutate(current.id, {
                  onSuccess: () => router.push("/console/roles"),
                  onError: (err) => {
                    setDeleteOpen(false);
                    setFeedback({ tone: "ko", text: handleApiError(err).message });
                  },
                })
              }
            >
              Supprimer définitivement
            </Button>
          </>
        }
      />
    </>
  );
}


