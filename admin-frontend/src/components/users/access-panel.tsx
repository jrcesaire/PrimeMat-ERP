/**
 * Panneau « Accès » d'un compte : révocation, réactivation, mot de passe,
 * suppression.
 *
 * Chaque action irréversible passe par une confirmation qui **nomme la cible** et
 * annonce la conséquence. La suppression n'est proposée que si le compte n'a
 * rien laissé dans l'historique (Q-06) : sinon le bouton est absent et la raison
 * est écrite — un bouton désactivé sans explication est une devinette.
 */
"use client";

import { useState } from "react";
import { KeyRound, ShieldCheck, ShieldOff, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Modal } from "@/components/ui/modal";
import {
  useDeleteUser,
  useReactivateUser,
  useResetUserPassword,
  useRevokeUser,
} from "@/hooks/useUsersAdmin";
import { handleApiError } from "@/lib/api/client";
import type { UserAdminDetail } from "@/lib/types";

import { GeneratedPasswordDialog } from "./generated-password";

type PendingAction = "revoke" | "reset" | "delete" | null;

export function AccessPanel({
  user,
  onDeleted,
}: {
  user: UserAdminDetail;
  onDeleted: () => void;
}) {
  const revoke = useRevokeUser(user.id);
  const reactivate = useReactivateUser(user.id);
  const resetPassword = useResetUserPassword(user.id);
  const remove = useDeleteUser();

  const [pending, setPending] = useState<PendingAction>(null);
  const [error, setError] = useState<string | null>(null);
  const [generated, setGenerated] = useState<string | null>(null);

  const fail = (err: unknown) => setError(handleApiError(err).message);

  const confirm = () => {
    setError(null);
    if (pending === "revoke") {
      revoke.mutate(undefined, { onError: fail, onSuccess: () => setPending(null) });
    }
    if (pending === "reset") {
      resetPassword.mutate(undefined, {
        onError: fail,
        onSuccess: (data) => {
          setPending(null);
          setGenerated(data.generated_password ?? "");
        },
      });
    }
    if (pending === "delete") {
      remove.mutate(user.id, {
        onError: fail,
        onSuccess: () => {
          setPending(null);
          onDeleted();
        },
      });
    }
  };

  const busy =
    revoke.isPending ||
    reactivate.isPending ||
    resetPassword.isPending ||
    remove.isPending;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Accès</CardTitle>
      </CardHeader>

      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-control border border-line px-3 py-2.5">
          <div className="min-w-0">
            <p className="text-body font-medium text-ink">
              {user.is_active ? "Accès ouvert" : "Accès révoqué"}
            </p>
            <p className="text-small text-muted">
              {user.is_active
                ? "La révocation suspend le compte et coupe immédiatement ses sessions."
                : "Le compte ne peut plus se connecter ; les sessions ouvertes ont été coupées."}
            </p>
          </div>
          {user.is_active ? (
            <Button
              variant="destructive"
              size="sm"
              onClick={() => setPending("revoke")}
              disabled={busy || user.is_superuser}
              title={
                user.is_superuser
                  ? "Un superadministrateur ne se révoque pas depuis cet écran."
                  : undefined
              }
            >
              <ShieldOff className="h-4 w-4" aria-hidden="true" />
              Révoquer
            </Button>
          ) : (
            <Button
              variant="default"
              size="sm"
              onClick={() => reactivate.mutate(undefined, { onError: fail })}
              loading={reactivate.isPending}
            >
              {!reactivate.isPending && (
                <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              )}
              Réactiver
            </Button>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 rounded-control border border-line px-3 py-2.5">
          <div className="min-w-0">
            <p className="text-body font-medium text-ink">Mot de passe</p>
            <p className="text-small text-muted">
              Génère un mot de passe provisoire, coupe les sessions et impose le
              changement à la prochaine connexion.
            </p>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => setPending("reset")}
            disabled={busy}
          >
            <KeyRound className="h-4 w-4" aria-hidden="true" />
            Réinitialiser
          </Button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 rounded-control border border-line px-3 py-2.5">
          <div className="min-w-0">
            <p className="text-body font-medium text-ink">Suppression</p>
            <p className="text-small text-muted">
              {user.has_history
                ? "Ce compte a réalisé des actions journalisées : la suppression est refusée, utilisez la révocation."
                : "Aucune action enregistrée pour ce compte : la suppression définitive est possible."}
            </p>
          </div>
          {!user.has_history && (
            <Button
              variant="destructive"
              size="sm"
              onClick={() => setPending("delete")}
              disabled={busy}
            >
              <Trash2 className="h-4 w-4" aria-hidden="true" />
              Supprimer
            </Button>
          )}
        </div>

        <div aria-live="polite" className="min-h-[20px]">
          {error && <p className="text-body text-danger">{error}</p>}
        </div>
      </div>

      <Modal
        open={pending !== null}
        onClose={() => setPending(null)}
        tone={pending === "delete" ? "danger" : "neutral"}
        title={
          pending === "revoke"
            ? "Révoquer l'accès ?"
            : pending === "reset"
              ? "Réinitialiser le mot de passe ?"
              : "Supprimer ce compte ?"
        }
        description={
          pending === "revoke"
            ? `${user.first_name} ${user.last_name} ne pourra plus se connecter et ses sessions en cours seront coupées.`
            : pending === "reset"
              ? `Un mot de passe provisoire sera généré pour ${user.email} ; ses sessions en cours seront coupées.`
              : `Le compte de ${user.first_name} ${user.last_name} sera définitivement supprimé. Cette action est irréversible.`
        }
        footer={
          <>
            <Button variant="outline" onClick={() => setPending(null)} disabled={busy}>
              Annuler
            </Button>
            <Button
              variant={
                pending === "revoke" || pending === "delete" ? "destructive" : "default"
              }
              onClick={confirm}
              loading={busy}
            >
              {pending === "revoke"
                ? "Révoquer l'accès"
                : pending === "reset"
                  ? "Générer un mot de passe"
                  : "Supprimer définitivement"}
            </Button>
          </>
        }
      />

      <GeneratedPasswordDialog
        open={generated !== null}
        onClose={() => setGenerated(null)}
        email={user.email}
        password={generated}
        title="Nouveau mot de passe provisoire"
      />
    </Card>
  );
}

