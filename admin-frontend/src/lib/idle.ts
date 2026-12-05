/**
 * Verrou d'inactivité de la console (Q-04).
 *
 * Décision retenue : jeton court (15 min côté API) **et** verrou après 20 min
 * sans interaction, avec reprise par mot de passe. Le verrou est une exigence
 * d'exploitation, pas de sécurité absolue : il empêche qu'un poste laissé
 * ouvert permette de changer les droits de quelqu'un.
 *
 * Toute la logique est ici, sans React ni `Date.now()` implicite : elle est
 * testée sur des valeurs fixes.
 */

/** Inactivité au-delà de laquelle la console se verrouille. */
export const IDLE_LIMIT_MS = 20 * 60 * 1000;

/** Préavis : la console prévient une minute avant de se verrouiller. */
export const IDLE_WARNING_MS = 60 * 1000;

/** Le délai est-il dépassé ? (`>=` : la limite exacte verrouille déjà) */
export function isIdleExpired(
  lastActivityAt: number,
  now: number,
  limit: number = IDLE_LIMIT_MS,
): boolean {
  if (!Number.isFinite(lastActivityAt)) return true;
  return now - lastActivityAt >= limit;
}

/** Temps restant avant verrouillage (0 une fois expiré). */
export function idleRemainingMs(
  lastActivityAt: number,
  now: number,
  limit: number = IDLE_LIMIT_MS,
): number {
  if (!Number.isFinite(lastActivityAt)) return 0;
  return Math.max(0, limit - (now - lastActivityAt));
}

/** Faut-il afficher le préavis ? (dernière minute avant verrouillage) */
export function shouldWarnIdle(
  lastActivityAt: number,
  now: number,
  limit: number = IDLE_LIMIT_MS,
  warning: number = IDLE_WARNING_MS,
): boolean {
  const remaining = idleRemainingMs(lastActivityAt, now, limit);
  return remaining > 0 && remaining <= warning;
}

/** Libellé du compte à rebours du préavis (« 38 s »). */
export function formatCountdown(ms: number): string {
  const seconds = Math.max(0, Math.ceil(ms / 1000));
  return `${seconds} s`;
}
