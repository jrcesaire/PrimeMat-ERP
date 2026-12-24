/**
 * Tests du formulaire de compte de trésorerie (préremplissage + charge utile).
 */
import {
  buildTreasuryAccountPayload,
  EMPTY_TREASURY_ACCOUNT_FORM,
  treasuryFormFromAccount,
} from "./treasury-account";
import type { TreasuryAccount } from "./types";

const compte: TreasuryAccount = {
  id: 7,
  company_id: 1,
  code: "BQ1",
  name: "Banque Ecobank",
  account_code: "511",
  bank_name: "Ecobank Burkina",
  account_number: null,
  currency: "XOF",
  is_active: true,
};

describe("treasuryFormFromAccount", () => {
  it("renvoie un formulaire vierge sans compte", () => {
    expect(treasuryFormFromAccount(null)).toEqual(EMPTY_TREASURY_ACCOUNT_FORM);
    expect(treasuryFormFromAccount(undefined).account_code).toBe("521000");
  });

  it("préremplit tous les champs depuis le compte existant", () => {
    expect(treasuryFormFromAccount(compte)).toEqual({
      code: "BQ1",
      name: "Banque Ecobank",
      account_code: "511",
      bank_name: "Ecobank Burkina",
      account_number: "",
      currency: "XOF",
      is_active: true,
    });
  });

  it("restitue l'état désactivé du compte", () => {
    expect(treasuryFormFromAccount({ ...compte, is_active: false }).is_active).toBe(
      false,
    );
  });
});

describe("buildTreasuryAccountPayload", () => {
  it("détoure les champs et normalise la devise", () => {
    expect(
      buildTreasuryAccountPayload({
        ...EMPTY_TREASURY_ACCOUNT_FORM,
        code: " CAI2 ",
        name: "  Caisse annexe ",
        account_code: " 531 ",
        currency: "xof",
      }),
    ).toEqual({
      code: "CAI2",
      name: "Caisse annexe",
      account_code: "531",
      bank_name: null,
      account_number: null,
      currency: "XOF",
    });
  });

  it("remplace une devise vide par XOF", () => {
    expect(
      buildTreasuryAccountPayload({ ...EMPTY_TREASURY_ACCOUNT_FORM, currency: "  " })
        .currency,
    ).toBe("XOF");
  });

  it("ne met pas les champs facultatifs renseignés à null", () => {
    const payload = buildTreasuryAccountPayload({
      ...EMPTY_TREASURY_ACCOUNT_FORM,
      bank_name: " SGCI ",
      account_number: " CI93 0001 ",
    });
    expect(payload.bank_name).toBe("SGCI");
    expect(payload.account_number).toBe("CI93 0001");
  });
});
