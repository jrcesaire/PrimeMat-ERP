/**
 * Fenêtre de service WhatsApp de 24 h — miroir de
 * `backend/app/core/notifications/window.py`.
 *
 * Sert uniquement à **expliquer** à l'utilisateur ce qui va se passer :
 * message libre (fenêtre ouverte) ou modèle approuvé (fenêtre fermée).
 * Le backend reste l'autorité et applique la même règle.
 */

/** Durée de la fenêtre de service. */
export const WINDOW_HOURS = 24;

/** États possibles. */
export type WindowStateName = "open" | "closed" | "unknown";

export interface WindowState {
  state: WindowStateName;
  remainingHours: number;
}

/**
 * Calcule l'état de la fenêtre à partir du dernier message entrant.
 *
 * Une date absente ou invalide donne `unknown` : le backend exigera alors un
 * modèle, l'interface doit donc l'annoncer.
 */
export function whatsappWindowState(
  lastInboundAt: string | Date | null | undefined,
  now: Date = new Date(),
): WindowState {
  if (!lastInboundAt) return { state: "unknown", remainingHours: 0 };

  const inbound = lastInboundAt instanceof Date ? lastInboundAt : new Date(lastInboundAt);
  if (Number.isNaN(inbound.getTime())) return { state: "unknown", remainingHours: 0 };

  const elapsedMs = now.getTime() - inbound.getTime();
  const remainingMs = WINDOW_HOURS * 3600 * 1000 - elapsedMs;
  if (remainingMs <= 0) return { state: "closed", remainingHours: 0 };

  return {
    state: "open",
    remainingHours: Math.max(0, Math.ceil(remainingMs / 3_600_000)),
  };
}

/** Libellé affiché dans le dialogue d'envoi. */
export function windowLabel(state: WindowState): string {
  if (state.state === "open") {
    return `Fenêtre ouverte — expire dans ${state.remainingHours} h`;
  }
  if (state.state === "closed") {
    return "Fenêtre fermée — un modèle approuvé sera utilisé";
  }
  return "Aucun message entrant — un modèle approuvé sera utilisé";
}
