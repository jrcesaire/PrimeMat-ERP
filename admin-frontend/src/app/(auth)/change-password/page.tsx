/**
 * Changement de mot de passe imposé (Q-14).
 *
 * Écran de la famille `(auth)` : il s'affiche **avant** la coquille de la
 * console. C'est volontaire — un compte sous mot de passe provisoire n'a accès à
 * rien (le serveur répond `403 password_change_required`), lui montrer une barre
 * latérale serait un mensonge d'interface.
 *
 * Deux garanties côté produit :
 *  - le mot de passe **actuel** est demandé, même quand le changement est imposé :
 *    un jeton laissé ouvert ne suffit pas à prendre le compte ;
 *  - le serveur réémet un jeton (l'ancien meurt avec `token_version`), donc la
 *    session continue au lieu de renvoyer l'utilisateur au formulaire de
 *    connexion après lui avoir fait faire ce qu'on exigeait de lui.
 */
"use client";

import { useState } from "react";
import { KeyRound } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorAlert } from "@/components/ui/error-alert";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useChangePassword, useCurrentUser, useLogout } from "@/hooks/useAuth";
import { handleApiError } from "@/lib/api/client";
import { passwordError, passwordStrength } from "@/lib/password";

export default function ChangePasswordPage() {
  const { data: user } = useCurrentUser();
  const change = useChangePassword();
  const logout = useLogout();

  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState<string | null>(null);

  const strength = passwordStrength(next);

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const invalid = passwordError(current, next, confirmation);
    setError(invalid);
    if (invalid) return;
    change.mutate(
      { currentPassword: current, newPassword: next },
      {
        onError: (failure) => {
          const failureMessage = handleApiError(failure).message;
          const code = handleApiError(failure).code;
          setError(
            code === "wrong_password"
              ? "Le mot de passe actuel est incorrect."
              : code === "same_password"
                ? "Le nouveau mot de passe doit être différent de l'ancien."
                : failureMessage,
          );
        },
      },
    );
  };

  return (
    <main className="console-edge flex min-h-screen items-center justify-center bg-canvas px-6 py-10">
      <div className="w-full max-w-[440px]">
        <header className="mb-5">
          <h1 className="text-heading font-semibold text-ink">Changer votre mot de passe</h1>
          <p className="mt-1 text-body text-muted">
            {user?.must_change_password
              ? "Votre mot de passe a été créé par un administrateur. Choisissez le vôtre pour ouvrir la console."
              : "Choisissez un nouveau mot de passe."}
          </p>
          {user?.email && (
            <p className="mt-1 text-small text-faint">Compte : {user.email}</p>
          )}
        </header>

        {change.isError && error === null && (
          <div className="mb-4">
            <ErrorAlert message={handleApiError(change.error).message} />
          </div>
        )}

        <Card>
          <CardHeader>
            <CardTitle>Sécurité du compte</CardTitle>
          </CardHeader>

          <form onSubmit={submit} noValidate className="flex flex-col gap-3">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="current-password">Mot de passe actuel</Label>
              <Input
                id="current-password"
                name="current-password"
                type="password"
                autoComplete="current-password"
                required
                value={current}
                onChange={(event) => setCurrent(event.target.value)}
              />
            </div>

            <div className="flex flex-col gap-1.5">
              <Label htmlFor="new-password">Nouveau mot de passe</Label>
              <Input
                id="new-password"
                name="new-password"
                type="password"
                autoComplete="new-password"
                required
                value={next}
                onChange={(event) => setNext(event.target.value)}
                aria-describedby="new-password-help"
              />
              <p id="new-password-help" className="text-small text-faint">
                8 caractères minimum · robustesse : {strength.label}
              </p>
            </div>

            <div className="flex flex-col gap-1.5">
              <Label htmlFor="confirm-password">Confirmer</Label>
              <Input
                id="confirm-password"
                name="confirm-password"
                type="password"
                autoComplete="new-password"
                required
                value={confirmation}
                onChange={(event) => setConfirmation(event.target.value)}
              />
            </div>

            <div aria-live="polite" className="min-h-[20px]">
              {error && <p className="text-body text-danger">{error}</p>}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button type="submit" loading={change.isPending}>
                {!change.isPending && <KeyRound className="h-4 w-4" aria-hidden="true" />}
                Enregistrer le mot de passe
              </Button>
              <Button
                type="button"
                variant="ghost"
                onClick={() => logout.mutate()}
                disabled={logout.isPending}
              >
                Se déconnecter
              </Button>
            </div>
          </form>
        </Card>
      </div>
    </main>
  );
}
