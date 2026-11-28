/**
 * Tests de la fenêtre de service WhatsApp (lot L3).
 */
import { WINDOW_HOURS, whatsappWindowState, windowLabel } from "./whatsapp-window";

const NOW = new Date("2026-11-09T12:00:00.000Z");

function hoursAgo(hours: number): Date {
  return new Date(NOW.getTime() - hours * 3_600_000);
}

describe("whatsappWindowState", () => {
  it("signale l'absence de message entrant", () => {
    expect(whatsappWindowState(null, NOW)).toEqual({ state: "unknown", remainingHours: 0 });
  });

  it("signale une date invalide", () => {
    expect(whatsappWindowState("pas-une-date", NOW).state).toBe("unknown");
  });

  it("ouvre la fenêtre pour un message récent", () => {
    const state = whatsappWindowState(hoursAgo(1), NOW);
    expect(state.state).toBe("open");
    expect(state.remainingHours).toBe(23);
  });

  it("garde la fenêtre ouverte à 23 h", () => {
    const state = whatsappWindowState(hoursAgo(23), NOW);
    expect(state.state).toBe("open");
    expect(state.remainingHours).toBe(1);
  });

  it("ferme la fenêtre au-delà de 24 h", () => {
    const state = whatsappWindowState(hoursAgo(25), NOW);
    expect(state.state).toBe("closed");
    expect(state.remainingHours).toBe(0);
  });

  it("accepte une date ISO", () => {
    expect(whatsappWindowState(hoursAgo(2).toISOString(), NOW).state).toBe("open");
  });
});

describe("windowLabel", () => {
  it("annonce le temps restant quand la fenêtre est ouverte", () => {
    const label = windowLabel(whatsappWindowState(hoursAgo(6), NOW));
    expect(label).toContain("Fenêtre ouverte");
    expect(label).toContain("18 h");
  });

  it("annonce le modèle quand la fenêtre est fermée", () => {
    expect(windowLabel({ state: "closed", remainingHours: 0 })).toContain("modèle");
  });

  it("annonce le modèle sans message entrant", () => {
    expect(windowLabel({ state: "unknown", remainingHours: 0 })).toContain("Aucun message");
  });
});

describe("WINDOW_HOURS", () => {
  it("vaut 24 heures", () => {
    expect(WINDOW_HOURS).toBe(24);
  });
});
