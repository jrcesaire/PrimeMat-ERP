/**
 * Console — création d'un rôle.
 *
 * Le rôle créé est **toujours personnalisé** : le serveur force `is_system` à
 * faux. Un rôle système fabriqué depuis l'interface serait un rôle que plus
 * personne ne pourrait corriger (Q-09).
 */
"use client";

import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { ShieldCheck } from "lucide-react";

import { PermissionMatrix } from "@/components/roles/permission-matrix";
import { RolePreview } from "@/components/roles/role-preview";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorAlert } from "@/components/ui/error-alert";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Modal } from "@/components/ui/modal";
import { LoadingBlock } from "@/components/ui/skeleton";
import { useCreateRole, usePermissionCatalog } from "@/hooks/useRolesAdmin";
import { handleApiError } from "@/lib/api/client";
import { buildMatrix } from "@/lib/permissions";

const CODE_PATTERN = /^[a-z][a-z0-9_]{1,49}$/;

export function NewRoleDialog({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const catalog = usePermissionCatalog();
  const create = useCreateRole();

  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [description, setDescription] = useState("");
  const [selected, setSelected] = useState<number[]>([]);
  const [error, setError] = useState<string | null>(null);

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

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);

    if (!name.trim()) {
      setError("Le nom du rôle est obligatoire.");
      return;
    }
    if (!CODE_PATTERN.test(code.trim())) {
      setError(
        "Le code doit commencer par une lettre et ne contenir que des minuscules, chiffres ou tirets bas.",
      );
      return;
    }

    create.mutate(
      {
        name: name.trim(),
        code: code.trim(),
        description: description.trim() || null,
        permission_ids: selected,
      },
      {
        onSuccess: (role) => router.push(`/console/roles/${role.id}`),
        onError: (err) => setError(handleApiError(err).message),
      },
    );
  };

  return (
    <Modal
      open
      onClose={onClose}
      title="Nouveau rôle"
      description="Composez les accès module par module. Le total est recalculé à chaque case cochée."
      size="xl"
      dismissOnOverlay={false}
    >
      <form onSubmit={submit} noValidate className="flex flex-col gap-4">
        <Card>
          <CardHeader>
            <CardTitle>Identité du rôle</CardTitle>
          </CardHeader>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="role-name">Nom</Label>
              <Input
                id="role-name"
                name="name"
                autoComplete="off"
                required
                placeholder="Chef de dépôt"
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="role-code">Code</Label>
              <Input
                id="role-code"
                name="code"
                autoComplete="off"
                spellCheck={false}
                required
                placeholder="chef_depot"
                value={code}
                onChange={(event) => setCode(event.target.value.toLowerCase())}
              />
              <p className="text-small text-faint">
                Identifiant technique, unique dans l&apos;entreprise.
              </p>
            </div>
            <div className="flex flex-col gap-1.5 sm:col-span-2">
              <Label htmlFor="role-description">Description (facultative)</Label>
              <Input
                id="role-description"
                name="description"
                autoComplete="off"
                placeholder="À quoi sert ce rôle, en une phrase"
                value={description}
                onChange={(event) => setDescription(event.target.value)}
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
          />
        )}

        <Card>
          <CardHeader>
            <CardTitle>Ce que ce rôle ouvre</CardTitle>
          </CardHeader>
          <RolePreview codes={selectedCodes} />
        </Card>

        <div aria-live="polite" className="min-h-[20px]">
          {error && <p className="text-body text-danger">{error}</p>}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" loading={create.isPending}>
            {!create.isPending && (
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            )}
            Créer le rôle
          </Button>
          <Button type="button" variant="ghost" onClick={onClose}>
            Annuler
          </Button>
        </div>
      </form>
    </Modal>
  );
}

