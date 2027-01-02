import {
  conflictLines,
  formatMoment,
  parseAlertDays,
  pendingLabel,
  postState,
  relayAlert,
  relayBadge,
  type ActiveRelay,
  type RelayPost,
} from "@/lib/relay";

const status = (patch: Partial<ActiveRelay> = {}): ActiveRelay => ({
  relay: true,
  online: true,
  name: "Relais",
  agency_name: "Azaguié",
  server_url: "https://erp.exemple.ci",
  last_contact_at: null,
  last_sync_at: null,
  last_error: null,
  days_offline: 0,
  alert: false,
  max_days: 14,
  pending: [],
  ...patch,
});

const post = (patch: Partial<RelayPost> = {}): RelayPost => ({
  id: 1,
  name: "Relais",
  agency_id: 1,
  agency_name: "Azaguié",
  paired_at: "2027-01-02T08:00:00",
  last_seen_at: null,
  last_sync_at: null,
  pending_count: 0,
  same_version: true,
  revoked_at: null,
  conflicts: 0,
  ...patch,
});

describe("état du poste relais", () => {
  it("distingue en ligne, hors ligne et coupure longue", () => {
    expect(relayBadge(status())).toEqual({ text: "En ligne", variant: "success" });
    expect(relayBadge(status({ online: false })).text).toBe("Hors ligne");
    expect(relayBadge(status({ online: false, days_offline: 4, alert: true }))).toEqual({
      text: "Hors ligne, 4 j",
      variant: "destructive",
    });
  });

  it("signale une fiche refusée même en ligne", () => {
    const pending = [{ label: "Devis X", queued_at: "", error: "Client inconnu" }];
    expect(relayBadge(status({ pending })).variant).toBe("warning");
  });

  it("avertit selon les jours restants", () => {
    expect(relayAlert(status())).toBeNull();
    expect(relayAlert(status({ alert: true, days_offline: 7 }))).toContain("avant 7 jours");
    expect(relayAlert(status({ alert: true, days_offline: 13 }))).toContain("avant demain");
    expect(relayAlert(status({ alert: true, days_offline: 20 }))).toContain("dès que possible");
  });

  it("compte les envois en attente", () => {
    expect(pendingLabel(0)).toBe("Tout est envoyé");
    expect(pendingLabel(1)).toBe("1 élément à envoyer");
    expect(pendingLabel(3)).toBe("3 éléments à envoyer");
  });
});

describe("gestion des postes", () => {
  it("nomme l'état de chaque poste", () => {
    expect(postState(post()).text).toBe("Rattaché");
    expect(postState(post({ paired_at: null })).text).toBe("À rattacher");
    expect(postState(post({ same_version: false })).text).toBe("À mettre à jour");
    expect(postState(post({ revoked_at: "2027-01-02T08:00:00" })).text).toBe("Révoqué");
  });

  it("lit les seuils d'alerte", () => {
    expect(parseAlertDays("3, 7 ; 12")).toEqual([3, 7, 12]);
    for (const wrong of ["", "7, 3", "0, 3", "trois", "2.5"]) {
      expect(parseAlertDays(wrong)).toBeNull();
    }
  });

  it("lit les heures du serveur comme des heures UTC", () => {
    expect(formatMoment("2027-01-02T08:05:00", "Africa/Abidjan")).toContain("08:05");
    expect(formatMoment(null)).toBe("Jamais");
  });

  it("résume une saisie écartée", () => {
    const lines = conflictLines({
      id: 1,
      relay_name: "Relais",
      table: "quotes",
      record_id: 5,
      label: "Devis D-1",
      reason: "",
      created_at: "",
      payload: {
        reference: "D-1",
        notes: null,
        amount_total: "500",
        _children: { quote_lines: [{ description: "Ciment", quantity: "9", unit_price: "5" }] },
      },
    });
    expect(lines).toEqual([
      { label: "Devis", value: "D-1" },
      { label: "Total", value: "500" },
      { label: "Ciment", value: "9 × 5" },
    ]);
  });

  it("résume une livraison écartée et un stock négatif", () => {
    const base = { id: 1, relay_name: "Relais", record_id: 5, label: "", reason: "", created_at: "" };
    const lines = [{ description: "Ciment", quantity: "3.000" }];
    expect(
      conflictLines({
        ...base,
        table: "delivery_notes",
        payload: { reference: "BL-1", _children: { delivery_lines: lines } },
      }),
    ).toEqual([
      { label: "Bon de livraison", value: "BL-1" },
      { label: "Ciment", value: "3" },
    ]);
    expect(
      conflictLines({
        ...base,
        table: "stock_levels",
        payload: { product: "Brique", warehouse: "Dépôt", quantity_on_hand: -12 },
      }),
    ).toContainEqual({ label: "Stock", value: "-12" });
  });
});
