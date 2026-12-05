/**
 * Verrou d'inactivité (Q-04).
 *
 * Après 20 minutes sans interaction, l'écran se couvre d'un voile et demande le
 * mot de passe pour reprendre. Le préavis d'une minute évite la surprise.
 *
 * Choix d'implémentation :
 * - les événements d'activité écrivent dans une **référence** (aucun rendu par
 *   mouvement de souris) ;
 * - un intervalle d'une seconde publie l'état : c'est lui qui déclenche le
 *   verrou et le décompte du préavis ;
 * - la reprise renvoie une requête de connexion : les jetons sont réémis, ce qui
 *   remet aussi à zéro la durée de vie du jeton d'accès.
 */
"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { LockKeyhole } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiClient, handleApiError } from "@/lib/api/client";
import { setTokens } from "@/lib/auth/auth";
import {
  formatCountdown,
  idleRemainingMs,
  isIdleExpired,
  shouldWarnIdle,
} from "@/lib/idle";

const ACTIVITY_EVENTS = [
  "mousemove",
  "mousedown",
  "keydown",
  "touchstart",
  "scroll",
] as const;

export function IdleLock({ email }: { email: string }) {
  const lastActivityRef = useRef<number>(Date.now());
  const [snapshot, setSnapshot] = useState<{ last: number; now: number }>({
    last: Date.now(),
    now: Date.now(),
  });
  const [locked, setLocked] = useState(false);
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const passwordRef = useRef<HTMLInputElement>(null);

  const bump = useCallback(() => {
    lastActivityRef.current = Date.now();
  }, []);

  useEffect(() => {
    ACTIVITY_EVENTS.forEach((event) =>
      window.addEventListener(event, bump, { passive: true }),
    );
    return () =>
      ACTIVITY_EVENTS.forEach((event) => window.removeEventListener(event, bump));
  }, [bump]);

  useEffect(() => {
    const id = window.setInterval(() => {
      setSnapshot({ last: lastActivityRef.current, now: Date.now() });
    }, 1000);
    return () => window.clearInterval(id);
  }, []);

  const expired = isIdleExpired(snapshot.last, snapshot.now);
  const warning = !expired && shouldWarnIdle(snapshot.last, snapshot.now);

  useEffect(() => {
    if (!expired) return;
    setLocked(true);
    setPassword("");
    setError(null);
    // Le champ doit recevoir le focus : sans cela, le clavier agit sur un écran
    // que l'utilisateur ne voit plus.
    window.setTimeout(() => passwordRef.current?.focus(), 0);
  }, [expired]);

  const unlock = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const response = await apiClient.post("/core/auth/login", {
        email,
        password,
      });
      setTokens(response.data);
      lastActivityRef.current = Date.now();
      setSnapshot({ last: Date.now(), now: Date.now() });
      setPassword("");
      setLocked(false);
    } catch (err) {
      const parsed = handleApiError(err);
      setError(
        parsed.status === 401
          ? "Mot de passe incorrect."
          : parsed.message,
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      {warning && !locked && (
        <div
          role="status"
          className="fixed bottom-4 left-1/2 z-40 -translate-x-1/2 rounded-card border border-line bg-surface px-4 py-2 text-small text-ink shadow-pop"
        >
          Verrouillage dans {formatCountdown(idleRemainingMs(snapshot.last, snapshot.now))}
        </div>
      )}

      {locked && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 px-4 backdrop-blur-sm"
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="idle-lock-title"
        >
          <Card className="w-full max-w-[380px] overscroll-contain">
            <div className="flex items-center gap-2">
              <LockKeyhole className="h-4 w-4 text-primary" aria-hidden="true" />
              <h2 id="idle-lock-title" className="text-title font-semibold text-ink">
                Console verrouillée
              </h2>
            </div>
            <p className="mt-1 text-body text-muted">
              Aucune activité depuis 20 minutes. Saisissez votre mot de passe pour
              reprendre.
            </p>

            <form className="mt-4 flex flex-col gap-3" onSubmit={unlock}>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="unlock-password">Mot de passe</Label>
                <Input
                  id="unlock-password"
                  ref={passwordRef}
                  type="password"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  invalid={Boolean(error)}
                />
              </div>

              <div aria-live="polite" className="min-h-[20px]">
                {error && <p className="text-body text-danger">{error}</p>}
              </div>

              <Button type="submit" loading={submitting} className="w-full">
                Reprendre
              </Button>
              <p className="text-small text-faint">
                Connecté en tant que {email}
              </p>
            </form>
          </Card>
        </div>
      )}
    </>
  );
}
