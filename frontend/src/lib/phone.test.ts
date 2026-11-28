/**
 * Tests de la normalisation des numéros (lot L3).
 *
 * Les cas reprennent ceux du backend (`tests/test_phone_e164.py`) : les deux
 * implémentations doivent rester alignées.
 */
import { formatPhoneDisplay, normalizePhone } from "./phone";

describe("normalizePhone", () => {
  it.each([
    "07 07 07 07 07",
    "0707070707",
    "+225 07 07 07 07 07",
    "+2250707070707",
    "00225 07 07 07 07 07",
    "07.07.07.07.07",
    "07-07-07-07-07",
    "(07) 07 07 07 07",
    "2250707070707",
  ])("normalise le numéro ivoirien %s", (raw) => {
    expect(normalizePhone(raw).value).toBe("+2250707070707");
  });

  it("conserve un numéro étranger déjà international", () => {
    expect(normalizePhone("+33 6 12 34 56 78").value).toBe("+33612345678");
  });

  it("utilise l'indicatif fourni", () => {
    expect(normalizePhone("06 12 34 56 78", "+33").value).toBe("+33612345678");
  });

  it("refuse un numéro trop court", () => {
    const result = normalizePhone("1234");
    expect(result.value).toBeNull();
    expect(result.error).toContain("invalide");
  });

  it("refuse un numéro absent", () => {
    expect(normalizePhone(null).error).toBe("Numéro absent");
    expect(normalizePhone("   ").error).toBe("Numéro absent");
  });

  it("refuse un indicatif par défaut vide", () => {
    expect(normalizePhone("0707070707", "").value).toBeNull();
  });
});

describe("formatPhoneDisplay", () => {
  it("groupe les numéros ivoiriens par deux", () => {
    expect(formatPhoneDisplay("+2250707070707")).toBe("+225 07 07 07 07 07");
  });

  it("renvoie une chaîne vide sans numéro", () => {
    expect(formatPhoneDisplay(null)).toBe("");
  });
});
