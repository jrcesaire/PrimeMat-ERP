import {
  ACCOUNT_DIGITS,
  customerCapacity,
  exampleAccount,
  exampleCustomerAccount,
} from "./account-numbering";

describe("nombre de chiffres des comptes", () => {
  it("donne des exemples à la bonne longueur", () => {
    expect(exampleAccount(7)).toBe("6053000");
    expect(exampleCustomerAccount(7)).toBe("4111001");
    for (const digits of ACCOUNT_DIGITS) {
      expect(exampleAccount(digits)).toHaveLength(digits);
      expect(exampleCustomerAccount(digits)).toHaveLength(digits);
    }
  });

  it("annonce le nombre de clients possibles", () => {
    expect(customerCapacity(7)).toBe(999);
    expect(customerCapacity(8)).toBe(9999);
  });
});
