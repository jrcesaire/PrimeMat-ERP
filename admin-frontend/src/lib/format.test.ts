/**
 * Tests de la mise en forme (logique pure, sans navigateur ni horloge réelle).
 */
import {
  SMALL_BASE,
  delta,
  formatCount,
  formatDate,
  formatDelta,
  formatRelative,
} from "./format";

/** `Intl` utilise une espace fine insécable (U+202F) en français. */
const normalize = (value: string) => value.replace(/[\u202f\u00a0]/g, " ");

const NOW = Date.parse("2026-12-04T12:00:00Z");
const ago = (ms: number) => new Date(NOW - ms);

describe("formatCount", () => {
  it("groupe les milliers", () => {
    expect(normalize(formatCount(1234))).toBe("1 234");
  });

  it("affiche zéro", () => {
    expect(formatCount(0)).toBe("0");
  });

  it("ne produit ni NaN ni Infinity", () => {
    expect(formatCount(Number.NaN)).toBe("0");
    expect(formatCount(Number.POSITIVE_INFINITY)).toBe("0");
  });
});

describe("formatDate", () => {
  it("met en forme une date ISO", () => {
    expect(formatDate("2026-12-04T10:00:00Z")).toMatch(/^\d{2}\/\d{2}\/\d{4}$/);
  });

  it("rend un tiret sur une date invalide plutôt qu'Invalid Date", () => {
    expect(formatDate("pas une date")).toBe("—");
  });
});

describe("formatRelative", () => {
  it("reste « à l'instant » sous la minute", () => {
    expect(formatRelative(ago(30_000), NOW)).toBe("à l'instant");
  });

  it("compte en minutes", () => {
    expect(formatRelative(ago(3 * 60_000), NOW)).toBe("il y a 3 min");
  });

  it("compte en heures", () => {
    expect(formatRelative(ago(5 * 3_600_000), NOW)).toBe("il y a 5 h");
  });

  it("dit « hier » pour un jour", () => {
    expect(formatRelative(ago(26 * 3_600_000), NOW)).toBe("hier");
  });

  it("compte en jours jusqu'à une semaine", () => {
    expect(formatRelative(ago(3 * 86_400_000), NOW)).toBe("il y a 3 jours");
  });

  it("revient à une date absolue au-delà d'une semaine", () => {
    expect(formatRelative(ago(30 * 86_400_000), NOW)).toMatch(/^\d{2}\/\d{2}\/\d{4}$/);
  });

  it("ne produit pas de durée négative si l'horloge avance", () => {
    expect(formatRelative(new Date(NOW + 60_000), NOW)).toBe("à l'instant");
  });

  it("rend un tiret sur une date invalide", () => {
    expect(formatRelative("pas une date", NOW)).toBe("—");
  });
});

describe("delta", () => {
  it("n'invente rien sans période de référence", () => {
    expect(delta(5, null)).toBeNull();
    expect(delta(5, undefined)).toBeNull();
  });

  it("refuse une base nulle (aucun pourcentage calculable)", () => {
    expect(delta(5, 0)).toBeNull();
  });

  it("calcule une hausse", () => {
    const change = delta(12, 10);
    expect(change).not.toBeNull();
    expect(change?.value).toBe(2);
    expect(change?.direction).toBe("up");
    expect(change?.ratio).toBeCloseTo(0.2);
    expect(change?.smallBase).toBe(false);
  });

  it("calcule une baisse", () => {
    const change = delta(8, 10);
    expect(change?.value).toBe(-2);
    expect(change?.direction).toBe("down");
  });

  it("reconnaît la stabilité", () => {
    expect(delta(10, 10)?.direction).toBe("flat");
  });

  it("signale une base trop petite pour un pourcentage", () => {
    expect(delta(3, 2)?.smallBase).toBe(true);
  });

  it("bascule au seuil exact", () => {
    expect(delta(6, SMALL_BASE)?.smallBase).toBe(false);
    expect(delta(6, SMALL_BASE - 1)?.smallBase).toBe(true);
  });
});

describe("formatDelta", () => {
  it("ne rend rien sans comparaison", () => {
    expect(formatDelta(null)).toBe("");
  });

  it("préfère « était N » sur une petite base", () => {
    expect(formatDelta(delta(3, 2))).toBe("était 2");
  });

  it("affiche un pourcentage de hausse", () => {
    expect(formatDelta(delta(12, 10))).toBe("↑ +20 %");
  });

  it("affiche un pourcentage de baisse", () => {
    expect(formatDelta(delta(8, 10))).toBe("↓ −20 %");
  });

  it("dit « stable » quand rien ne bouge", () => {
    expect(formatDelta(delta(10, 10))).toBe("stable");
  });
});
