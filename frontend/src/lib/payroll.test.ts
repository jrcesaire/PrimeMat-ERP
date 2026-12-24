import {
  estimateParts,
  estimateRicf,
  inputCodeFromLabel,
  monthPeriod,
  PAYSLIP_STATES,
  periodError,
  periodsOfMonth,
  stateDisplay,
  yearOptions,
} from "@/lib/payroll";

describe("paie", () => {
  it("nomme les états et garde lisible un état inconnu", () => {
    expect(stateDisplay(PAYSLIP_STATES, "verify")).toEqual({
      label: "À valider",
      tone: "warning",
    });
    expect(stateDisplay(PAYSLIP_STATES, "autre")).toEqual({
      label: "autre",
      tone: "neutral",
    });
  });

  it("estime les parts fiscales comme le serveur", () => {
    expect(estimateParts("single", 0)).toBe(1);
    expect(estimateParts("single", 1)).toBe(2);
    expect(estimateParts("married", 2)).toBe(3);
    expect(estimateParts("married", 12)).toBe(5);
    expect(estimateParts("married", 12, 4)).toBe(4);
  });

  it("calcule la réduction avec le montant paramétré", () => {
    expect(estimateRicf(3, 5500)).toBe(22000);
    expect(estimateRicf(1, 5500)).toBe(0);
    expect(estimateRicf(2, 6000)).toBe(12000);
  });

  it("propose les exercices récents et ceux des périodes", () => {
    expect(yearOptions([{ date_end: "2027-01-31" }], 2026)).toEqual([
      2027, 2026, 2025, 2024, 2023, 2022,
    ]);
  });

  it("propose les bornes exactes d'un mois", () => {
    expect(monthPeriod(2028, 1)).toEqual({
      name: "Paie février 2028",
      date_start: "2028-02-01",
      date_end: "2028-02-29",
      payment_date: "",
    });
    expect(periodError(monthPeriod(2026, 11))).toBeNull();
  });

  it("rattache une période au mois où elle se termine", () => {
    const shifted = { date_start: "2026-12-26", date_end: "2027-01-25" };
    expect(periodsOfMonth([shifted], 2027, 0)).toEqual([shifted]);
    expect(periodsOfMonth([shifted], 2026, 11)).toEqual([]);
  });

  it("refuse une période incomplète ou inversée", () => {
    const ok = { name: "Paie", date_start: "2026-01-01", date_end: "2026-01-31" };
    expect(periodError(ok)).toBeNull();
    expect(periodError({ ...ok, name: " " })).toMatch(/obligatoires/);
    expect(periodError({ ...ok, date_end: "2025-12-31" })).toMatch(/suivre/);
  });

  it("déduit le code d'une prime de son libellé", () => {
    expect(inputCodeFromLabel("Prime d'été ")).toBe("PRIME_D_ETE");
    expect(inputCodeFromLabel("Transport")).toBe("TRANSPORT");
  });
});
