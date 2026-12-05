/**
 * Console — liste des rôles.
 *
 * Deux informations guident la décision : combien de permissions le rôle porte
 * et combien de comptes l'utilisent. Un rôle « système » est verrouillé : la
 * seule action possible est sa **duplication** (Q-09).
 */
"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Copy, Plus, ShieldCheck } from "lucide-react";

import { PageHeader } from "@/components/console/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ErrorAlert } from "@/components/ui/error-alert";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Modal } from "@/components/ui/modal";
import { LoadingBlock } from "@/components/ui/skeleton";
import { useDuplicateRole, useRolesAdmin } from "@/hooks/useRolesAdmin";
import { handleApiError } from "@/lib/api/client";
import { formatCount } from "@/lib/format";
import type { RoleSummary } from "@/lib/types";

export default function RolesPage() {
  const router = useRouter();
  const { data, isLoading, isError, error, refetch } = useRolesAdmin();
  const duplicate = useDuplicateRole();

  const [source, setSource] = useState<RoleSummary | null>(null);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const openDuplicate = (role: RoleSummary) => {
    setSource(role);
    setName(`${role.name} (copie)`);
    setCode(`${role.code}_copie`);
    setFormError(null);
  };

  const submitDuplicate = () => {
    if (!source) return;
    setFormError(null);
    duplicate.mutate(
      { roleId: source.id, name: name.trim(), code: code.trim() },
      {
        onSuccess: (created) => {
          setSource(null);
          router.push(`/console/roles/${created.id}`);
        },
        onError: (err) => setFormError(handleApiError(err).message),
      },
    );
  };

  const roles = data ?? [];
  const systemCount = roles.filter((role) => role.is_system).length;

  return (
    <>
      <PageHeader
        title="Rôles"
        description="Qu'ouvre exactement un rôle, et qui le porte. Les rôles système ne se modifient pas : ils se dupliquent."
        meta={
          data
            ? `${formatCount(roles.length)} rôle(s) · ${systemCount} système`
            : undefined
        }
        actions={
          <Link
            href="/console/roles/new"
            className="inline-flex h-10 items-center gap-2 rounded-control bg-[var(--btn-primary-bg)] px-4 text-body font-medium text-white transition-colors hover:bg-[var(--btn-primary-hover)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)] focus-visible:ring-offset-1"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Nouveau rôle
          </Link>
        }
      />

      {isError ? (
        <ErrorAlert
          message={handleApiError(error).message}
          onRetry={() => void refetch()}
        />
      ) : isLoading ? (
        <LoadingBlock label="Chargement des rôles…" />
      ) : roles.length === 0 ? (
        <div className="rounded-card border border-line bg-surface px-4 py-10 text-center">
          <ShieldCheck className="mx-auto h-5 w-5 text-faint" aria-hidden="true" />
          <p className="mt-2 text-body text-ink">Aucun rôle.</p>
          <p className="mt-1 text-small text-muted">
            Les rôles système sont créés au démarrage : vérifiez la synchronisation
            des permissions.
          </p>
        </div>
      ) : (
        <div className="relative overflow-x-auto rounded-card border border-line bg-surface">
          <table className="w-full border-collapse text-left">
            <caption className="sr-only">
              Rôles de l&apos;entreprise, leurs permissions et leurs porteurs
            </caption>
            <thead>
              <tr className="border-b border-line">
                <th scope="col" className="px-4 py-2.5 text-micro font-semibold uppercase tracking-wide text-faint">
                  Rôle
                </th>
                <th scope="col" className="px-4 py-2.5 text-micro font-semibold uppercase tracking-wide text-faint">
                  Type
                </th>
                <th scope="col" className="px-4 py-2.5 text-right text-micro font-semibold uppercase tracking-wide text-faint">
                  Permissions
                </th>
                <th scope="col" className="px-4 py-2.5 text-right text-micro font-semibold uppercase tracking-wide text-faint">
                  Comptes
                </th>
                <th scope="col" className="px-4 py-2.5">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {roles.map((role) => (
                <tr
                  key={role.id}
                  className="border-b border-line last:border-0 hover:bg-subtle"
                >
                  <td className="px-4 py-2.5">
                    <Link
                      href={`/console/roles/${role.id}`}
                      className="text-body font-medium text-ink hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
                    >
                      {role.name}
                    </Link>
                    <span className="ml-2 font-mono text-tiny text-faint">
                      {role.code}
                    </span>
                    {role.description && (
                      <p className="mt-0.5 max-w-[60ch] truncate text-small text-muted">
                        {role.description}
                      </p>
                    )}
                  </td>
                  <td className="px-4 py-2.5">
                    {role.is_system ? (
                      <Badge variant="secondary">Système</Badge>
                    ) : (
                      <Badge variant="info">Personnalisé</Badge>
                    )}
                    {!role.is_active && (
                      <Badge variant="warning" className="ml-1">
                        Inactif
                      </Badge>
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-right tabular text-body text-ink">
                    {role.permission_count}
                  </td>
                  <td className="px-4 py-2.5 text-right tabular text-body text-ink">
                    {role.user_count}
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    <div className="flex items-center justify-end gap-1">
                      <Link
                        href={`/console/roles/${role.id}`}
                        className="rounded-control px-2 py-1 text-small font-medium text-primary hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
                      >
                        Ouvrir
                      </Link>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => openDuplicate(role)}
                        title="Créer une copie modifiable"
                      >
                        <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                        Dupliquer
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal
        open={source !== null}
        onClose={() => setSource(null)}
        title="Dupliquer le rôle"
        description={
          source
            ? `Une copie de « ${source.name} » sera créée avec ses ${source.permission_count} permissions, puis modifiable librement.`
            : undefined
        }
        footer={
          <>
            <Button variant="outline" onClick={() => setSource(null)}>
              Annuler
            </Button>
            <Button onClick={submitDuplicate} loading={duplicate.isPending}>
              Dupliquer
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="duplicate-name">Nom</Label>
            <Input
              id="duplicate-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              required
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="duplicate-code">Code</Label>
            <Input
              id="duplicate-code"
              value={code}
              onChange={(event) => setCode(event.target.value)}
              spellCheck={false}
              required
            />
          </div>
          <div aria-live="polite" className="min-h-[20px]">
            {formError && <p className="text-body text-danger">{formError}</p>}
          </div>
        </div>
      </Modal>
    </>
  );
}


