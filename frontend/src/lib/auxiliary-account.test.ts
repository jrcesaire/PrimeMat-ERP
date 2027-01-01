import {
  composeAuxiliaryAccount,
  partnerLabel,
  partnerRole,
  splitAuxiliaryAccount,
} from "./auxiliary-account";

const ROOTS = ["4111", "4112", "4114", "4115"];

describe("compte auxiliaire", () => {
  it("assemble le compte collectif et le numéro", () => {
    expect(composeAuxiliaryAccount("4111", "1", 7)).toBe("4111001");
    expect(composeAuxiliaryAccount("4011", " 0 12 ", 7)).toBe("4011012");
    expect(composeAuxiliaryAccount("412", "7", 7)).toBe("4120007");
    expect(composeAuxiliaryAccount("4111", "", 7)).toBe("");
    expect(composeAuxiliaryAccount("4111", "000", 7)).toBe("");
  });

  it("garde une longueur fixe pendant la frappe", () => {
    // « 001 » affiché, puis « 2 » tapé à la suite : le numéro devient 12.
    expect(composeAuxiliaryAccount("4111", "0012", 7)).toBe("4111012");
    expect(composeAuxiliaryAccount("4111", "999", 7)).toBe("4111999");
    expect(composeAuxiliaryAccount("4111", "1000", 7)).toBeNull();
    expect(composeAuxiliaryAccount("4111", "1000", 8)).toBe("41111000");
  });

  it("retrouve le collectif et le numéro d'un compte existant", () => {
    expect(splitAuxiliaryAccount("4111001", ROOTS)).toEqual({ root: "4111", number: "001" });
    expect(splitAuxiliaryAccount("4114012", ROOTS)).toEqual({ root: "4114", number: "012" });
    expect(splitAuxiliaryAccount("4120001", ["412", "411"])).toEqual({ root: "412", number: "0001" });
  });

  it("propose le collectif par défaut sans compte", () => {
    expect(splitAuxiliaryAccount(null, ROOTS)).toEqual({ root: "4111", number: "" });
    expect(splitAuxiliaryAccount("", [])).toEqual({ root: "", number: "" });
  });

  it("traduit les deux cases en rôle", () => {
    expect(partnerRole(true, false)).toBe("client");
    expect(partnerRole(false, true)).toBe("supplier");
    expect(partnerRole(true, true)).toBe("both");
  });

  it("affiche le compte devant le nom", () => {
    expect(partnerLabel("SITA", "4111001")).toBe("4111001 — SITA");
    expect(partnerLabel("SITA", null)).toBe("SITA");
  });
});
