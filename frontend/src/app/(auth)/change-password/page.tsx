/**
 * Changement de mot de passe imposé (Q-14) — côté ERP.
 *
 * La plupart des comptes créés depuis la console sont destinés à l'**ERP**,
 * pas à la console : c'est donc ici que la contrainte doit se voir. Un compte
 * créé par un administrateur (ou dont le mot de passe vient d'être réinitialisé)
 * arrive sur cet écran — le serveur répond `403 password_change_required`
 * partout ailleurs, et le garde global (`PasswordChangeGate`) y conduit depuis
 * n'importe quelle page.
 *
 * Ce fichier vit dans le groupe `(auth)` : il hérite de la police et du fond de
 * l'écran de connexion, pour que l'enchaînement « connexion → choix du mot de
 * passe » ne ressemble pas à deux applications différentes.
 *
 * Le mot de passe **actuel** est exigé : un jeton laissé ouvert ne suffit pas à
 * s'approprier le compte. Le serveur réémet ensuite un jeton (l'ancien meurt
 * avec `token_version`), que l'on installe avant de repartir de l'accueil.
 */
"use client";

import { useEffect, useState } from "react";
import { isAuthenticated, setTokens } from "@/lib/auth/auth";
import { apiClient } from "@/lib/api/client";
import {
  PASSWORD_MIN_LENGTH,
  passwordError,
  type PasswordScope,
} from "@/lib/auth/password";
import type { Token } from "@/lib/types";

export default function ChangePasswordPage() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [forced, setForced] = useState(false);

  useEffect(() => {
    if (!isAuthenticated()) {
      window.location.replace("/login");
      return;
    }
    // Message adapté : contrainte imposée ou changement volontaire.
    apiClient
      .get<PasswordScope>("/core/auth/me")
      .then((response) => setForced(response.data.must_change_password === true))
      .catch(() => setForced(false));
  }, []);

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const invalid = passwordError(current, next, confirmation);
    setError(invalid);
    if (invalid) return;

    setPending(true);
    try {
      const response = await apiClient.post<Token>("/core/auth/change-password", {
        current_password: current,
        new_password: next,
      });
      // L'ancien jeton est mort côté serveur : on installe le nouveau, puis on
      // repart de l'accueil (qui décide de la suite : choix du site ou tableau
      // de bord).
      setTokens(response.data);
      window.location.replace("/");
    } catch (failure) {
      const detail = (failure as { response?: { data?: { detail?: unknown } } }).response
        ?.data?.detail;
      const shaped = (detail ?? {}) as { code?: string; message?: string };
      setError(
        shaped.code === "wrong_password"
          ? "Le mot de passe actuel est incorrect."
          : shaped.code === "same_password"
            ? "Le nouveau mot de passe doit être différent de l'ancien."
            : shaped.message || "Le changement a échoué. Réessayez.",
      );
      setPending(false);
    }
  };

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-[440px] flex-col justify-center px-6 py-10">
      <header className="mb-5">
        <h1 className="text-heading font-semibold text-ink">
          {forced ? "Choisissez votre mot de passe" : "Changer votre mot de passe"}
        </h1>
        <p className="mt-1 text-body text-muted">
          {forced
            ? "Votre mot de passe a été créé par un administrateur. Choisissez le vôtre pour accéder à l'ERP."
            : "Choisissez un nouveau mot de passe."}
        </p>
      </header>

      <form
        onSubmit={submit}
        noValidate
        className="flex flex-col gap-3 rounded-card border border-line bg-surface p-5"
      >
        <label className="flex flex-col gap-1.5">
          <span className="text-small font-medium text-ink">Mot de passe actuel</span>
          <input
            type="password"
            name="current-password"
            autoComplete="current-password"
            required
            value={current}
            onChange={(event) => setCurrent(event.target.value)}
            className="h-10 rounded-control border border-line bg-surface px-3 text-body text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
          />
        </label>

        <label className="flex flex-col gap-1.5">
          <span className="text-small font-medium text-ink">Nouveau mot de passe</span>
          <input
            type="password"
            name="new-password"
            autoComplete="new-password"
            required
            value={next}
            onChange={(event) => setNext(event.target.value)}
            className="h-10 rounded-control border border-line bg-surface px-3 text-body text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
          />
          <span className="text-small text-muted">
            {PASSWORD_MIN_LENGTH} caractères minimum.
          </span>
        </label>

        <label className="flex flex-col gap-1.5">
          <span className="text-small font-medium text-ink">Confirmer</span>
          <input
            type="password"
            name="confirm-password"
            autoComplete="new-password"
            required
            value={confirmation}
            onChange={(event) => setConfirmation(event.target.value)}
            className="h-10 rounded-control border border-line bg-surface px-3 text-body text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
          />
        </label>

        <div aria-live="polite" className="min-h-[20px]">
          {error && <p className="text-body text-danger">{error}</p>}
        </div>

        <button
          type="submit"
          disabled={pending}
          className="inline-flex h-10 items-center justify-center rounded-control bg-primary px-4 text-body font-medium text-surface hover:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)] disabled:opacity-60"
        >
          {pending ? "Enregistrement…" : "Enregistrer le mot de passe"}
        </button>
      </form>
    </main>
  );
}
