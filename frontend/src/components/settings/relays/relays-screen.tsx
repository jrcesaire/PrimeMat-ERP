/**
 * Paramètres › Postes relais : déclarer le poste d'une succursale, donner son
 * code de rattachement, suivre ses échanges. Réservé au superadministrateur.
 */
"use client";

import { useState } from "react";
import { Check, KeyRound, Plus, Unplug } from "lucide-react";

import { RelayRulesCard } from "@/components/settings/relays/relay-rules-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm";
import { EntityTable, type EntityColumn } from "@/components/ui/entity-table";
import { Field } from "@/components/ui/field";
import { FormDialog } from "@/components/ui/form-dialog";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { Select } from "@/components/ui/select";
import { useCurrentUser } from "@/hooks/useAuth";
import {
  useCreateRelay,
  useRelayAgencies,
  useRelayCode,
  useRelayConflicts,
  useRelayPosts,
  useRelayStatus,
  useResolveConflict,
  useRevokeRelay,
} from "@/hooks/useRelay";
import { handleApiError } from "@/lib/api/client";
import { conflictLines, formatMoment, postState, type RelayPost } from "@/lib/relay";

const COLUMNS: EntityColumn<RelayPost>[] = [
  {
    key: "name",
    header: "Poste",
    render: (row) => (
      <>
        <span className="font-medium text-ink">{row.name}</span>
        <span className="block text-small text-muted">{row.agency_name}</span>
      </>
    ),
  },
  {
    key: "state",
    header: "État",
    render: (row) => {
      const state = postState(row);
      return <Badge variant={state.variant}>{state.text}</Badge>;
    },
  },
  { key: "seen", header: "Dernier contact", render: (row) => formatMoment(row.last_seen_at) },
  {
    key: "sync",
    header: "Dernière synchronisation",
    render: (row) => formatMoment(row.last_sync_at),
  },
  {
    key: "pending",
    header: "À envoyer",
    align: "right",
    render: (row) => (row.paired_at ? row.pending_count : "—"),
  },
];

export function RelaysScreen() {
  const { data: user } = useCurrentUser();
  const { data: local } = useRelayStatus();
  const enabled = user?.is_superuser === true && local?.relay === false;
  const { data, error, isLoading } = useRelayPosts(enabled);
  const confirm = useConfirm();
  const renew = useRelayCode();
  const revoke = useRevokeRelay();
  const [adding, setAdding] = useState(false);
  const [code, setCode] = useState<{ name: string; code: string } | null>(null);
  const failure = renew.error ?? revoke.error;

  if (user && !user.is_superuser) {
    return <Notice tone="danger">Cet écran est réservé au superadministrateur.</Notice>;
  }
  if (local?.relay) {
    return (
      <p className="text-body text-muted">
        Cet ERP est lui-même un poste relais : les postes se gèrent sur le serveur.
      </p>
    );
  }

  const askCode = (post: RelayPost) =>
    renew.mutate(post.id, {
      onSuccess: (result) => setCode({ name: post.name, code: result.code }),
    });
  const askRevoke = async (post: RelayPost) => {
    const { confirmed } = await confirm({
      title: `Révoquer « ${post.name} » ?`,
      description:
        "Le poste ne pourra plus rien recevoir ni envoyer. Les saisies qu'il n'a pas encore " +
        "envoyées y resteront jusqu'à ce qu'un nouveau code lui soit donné.",
      confirmLabel: "Révoquer",
      tone: "danger",
    });
    if (confirmed) revoke.mutate(post.id);
  };

  return (
    <div className="space-y-6">
      {failure && <Notice tone="danger">{handleApiError(failure).message}</Notice>}
      <EntityTable
        columns={COLUMNS}
        rows={data?.posts ?? []}
        rowKey={(row) => row.id}
        loading={isLoading}
        error={error ? handleApiError(error).message : null}
        emptyLabel="Aucun poste relais déclaré."
        toolbar={
          <Button onClick={() => setAdding(true)} className="gap-1.5">
            <Plus className="h-4 w-4" />
            Ajouter un poste
          </Button>
        }
        rowActions={(row) => (
          <>
            <Button
              variant="ghost"
              size="sm"
              className="gap-1.5"
              disabled={renew.isPending}
              onClick={() => askCode(row)}
            >
              <KeyRound className="h-4 w-4" />
              Nouveau code
            </Button>
            {row.paired_at && !row.revoked_at && (
              <Button
                variant="ghost"
                size="sm"
                className="gap-1.5 text-danger"
                onClick={() => askRevoke(row)}
              >
                <Unplug className="h-4 w-4" />
                Révoquer
              </Button>
            )}
          </>
        )}
      />
      <Conflicts enabled={enabled} />
      {data && <RelayRulesCard rules={data.rules} />}
      {adding && (
        <AddRelay
          onClose={() => setAdding(false)}
          onCreated={(name, value) => {
            setAdding(false);
            setCode({ name, code: value });
          }}
        />
      )}
      {code && <CodeDialog {...code} onClose={() => setCode(null)} />}
    </div>
  );
}

function AddRelay({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: (name: string, code: string) => void;
}) {
  const { data: agencies } = useRelayAgencies();
  const create = useCreateRelay();
  const [name, setName] = useState("");
  const [agency, setAgency] = useState("");
  return (
    <FormDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title="Ajouter un poste relais"
      description="Le poste sert une seule succursale. Un code permettra de le rattacher."
      size="sm"
      submitLabel="Ajouter"
      pending={create.isPending}
      submitDisabled={name.trim().length < 2 || !agency}
      error={create.error ? handleApiError(create.error).message : null}
      onSubmit={() =>
        create.mutate(
          { name: name.trim(), agency_id: Number(agency) },
          { onSuccess: (post) => onCreated(post.name, post.code) },
        )
      }
    >
      <div className="space-y-4">
        <Field label="Succursale" required>
          {({ id }) => (
            <Select
              id={id}
              value={agency}
              onChange={(event) => {
                const picked = agencies?.find((item) => String(item.id) === event.target.value);
                setAgency(event.target.value);
                if (picked && !name) setName(`Relais ${picked.name}`);
              }}
            >
              <option value="">Choisir…</option>
              {agencies?.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field label="Nom du poste" required>
          {({ id }) => (
            <Input
              id={id}
              value={name}
              maxLength={80}
              onChange={(event) => setName(event.target.value)}
            />
          )}
        </Field>
      </div>
    </FormDialog>
  );
}

function CodeDialog({ name, code, onClose }: { name: string; code: string; onClose: () => void }) {
  const address = typeof window === "undefined" ? "" : window.location.origin;
  return (
    <FormDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Code de « ${name} »`}
      size="sm"
    >
      <div className="space-y-4 text-body text-ink">
        <p>Sur le poste relais, ouvrez l&apos;ERP puis saisissez :</p>
        <dl className="space-y-3">
          <div>
            <dt className="text-small text-muted">Adresse du serveur</dt>
            <dd className="break-all font-medium">{address}</dd>
          </div>
          <div>
            <dt className="text-small text-muted">Code</dt>
            <dd className="select-all text-heading font-semibold tracking-widest">{code}</dd>
          </div>
        </dl>
        <p className="text-small text-muted">
          Ce code sert une seule fois, pendant une heure. Il ne sera plus affiché.
        </p>
      </div>
    </FormDialog>
  );
}

function Conflicts({ enabled }: { enabled: boolean }) {
  const { data: conflicts } = useRelayConflicts(enabled);
  const resolve = useResolveConflict();
  if (!conflicts?.length) return null;
  return (
    <Card className="space-y-4 p-6">
      <div>
        <h2 className="text-title font-semibold text-ink">Saisies à vérifier</h2>
        <p className="text-body text-muted">
          Saisies faites à la fois sur un poste relais et sur le serveur, et articles vendus
          au-delà du stock. Chaque avis dit ce qui a été gardé et montre ce qui a été écarté.
        </p>
      </div>
      {resolve.error && <Notice tone="danger">{handleApiError(resolve.error).message}</Notice>}
      <ul className="divide-y divide-line">
        {conflicts.map((conflict) => (
          <li key={conflict.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
            <div className="min-w-0 text-body">
              <p className="font-medium text-ink">{conflict.label}</p>
              <p className="text-small text-muted">
                {conflict.relay_name}, {formatMoment(conflict.created_at)}. {conflict.reason}
              </p>
              <dl className="mt-2 space-y-0.5 text-small">
                {conflictLines(conflict).map((line, index) => (
                  <div key={index} className="flex gap-2">
                    <dt className="text-muted">{line.label} :</dt>
                    <dd className="text-ink">{line.value}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <Button
              variant="outline"
              size="sm"
              className="gap-1.5"
              disabled={resolve.isPending}
              onClick={() => resolve.mutate(conflict.id)}
            >
              <Check className="h-4 w-4" />
              Vérifié
            </Button>
          </li>
        ))}
      </ul>
    </Card>
  );
}
