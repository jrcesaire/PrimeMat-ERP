/**
 * Tests du verrou d'inactivité (Q-04) — valeurs fixes, aucune horloge réelle.
 */
import {
  IDLE_LIMIT_MS,
  IDLE_WARNING_MS,
  formatCountdown,
  idleRemainingMs,
  isIdleExpired,
  shouldWarnIdle,
} from "./idle";

const T0 = 1_700_000_000_000;

describe("constantes", () => {
  it("verrouille après 20 minutes", () => {
    expect(IDLE_LIMIT_MS).toBe(20 * 60 * 1000);
  });

  it("prévient la dernière minute", () => {
    expect(IDLE_WARNING_MS).toBe(60 * 1000);
  });
});

describe("isIdleExpired", () => {
  it("laisse passer l'activité récente", () => {
    expect(isIdleExpired(T0, T0 + 1000)).toBe(false);
  });

  it("verrouille à la limite exacte", () => {
    expect(isIdleExpired(T0, T0 + IDLE_LIMIT_MS)).toBe(true);
  });

  it("verrouille au-delà", () => {
    expect(isIdleExpired(T0, T0 + IDLE_LIMIT_MS + 1)).toBe(true);
  });

  it("verrouille si l'horodatage est inexploitable", () => {
    expect(isIdleExpired(Number.NaN, T0)).toBe(true);
  });

  it("accepte une limite personnalisée", () => {
    expect(isIdleExpired(T0, T0 + 5_000, 4_000)).toBe(true);
  });
});

describe("idleRemainingMs", () => {
  it("décompte le temps restant", () => {
    expect(idleRemainingMs(T0, T0 + 60_000)).toBe(IDLE_LIMIT_MS - 60_000);
  });

  it("tombe à zéro une fois expiré", () => {
    expect(idleRemainingMs(T0, T0 + IDLE_LIMIT_MS * 2)).toBe(0);
  });

  it("reste à zéro sur un horodatage invalide", () => {
    expect(idleRemainingMs(Number.NaN, T0)).toBe(0);
  });
});

describe("shouldWarnIdle", () => {
  it("se taît tant qu'il reste du temps", () => {
    expect(shouldWarnIdle(T0, T0 + 60_000)).toBe(false);
  });

  it("prévient dans la dernière minute", () => {
    expect(shouldWarnIdle(T0, T0 + IDLE_LIMIT_MS - 30_000)).toBe(true);
  });

  it("ne prévient plus une fois verrouillé", () => {
    expect(shouldWarnIdle(T0, T0 + IDLE_LIMIT_MS)).toBe(false);
  });
});

describe("formatCountdown", () => {
  it("arrondit à la seconde supérieure", () => {
    expect(formatCountdown(38_200)).toBe("39 s");
  });

  it("ne descend pas sous zéro", () => {
    expect(formatCountdown(-500)).toBe("0 s");
  });
});
