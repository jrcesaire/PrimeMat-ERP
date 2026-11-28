/**
 * Tests du préremplissage de l'adresse de facturation.
 */
import { partnerBillingAddress } from "./crm-address";
import type { Partner } from "./types";

const base: Partner = {
  id: 1,
  company_id: 1,
  name: "Client Test",
  code: null,
  role: "customer",
  entity_type: "company",
  gender: "unset",
  phone: null,
  email: null,
  website: null,
  tax_number: null,
  registration_number: null,
  credit_limit: null,
  payment_terms_days: null,
  default_discount: null,
  is_active: true,
  created_at: "",
  updated_at: "",
  contacts: [],
  addresses: [],
};

const address = {
  id: 10,
  partner_id: 1,
  address_type: "billing",
  label: null,
  line_1: "Rue du Marché 12",
  line_2: null,
  city: "Abidjan",
  state: null,
  postal_code: null,
  country: "CI",
  latitude: null,
  longitude: null,
  is_primary: true,
  company_id: 1,
};

describe("partnerBillingAddress", () => {
  it("renvoie une chaîne vide sans client", () => {
    expect(partnerBillingAddress(null)).toBe("");
    expect(partnerBillingAddress(undefined)).toBe("");
  });

  it("compose la première adresse avec la ville", () => {
    expect(
      partnerBillingAddress({ ...base, addresses: [address] }),
    ).toBe("Rue du Marché 12, Abidjan");
  });

  it("ignore les morceaux vides", () => {
    expect(
      partnerBillingAddress({
        ...base,
        addresses: [{ ...address, line_1: null, city: "Bouaké" }],
      }),
    ).toBe("Bouaké");
    expect(
      partnerBillingAddress({ ...base, addresses: [{ ...address, city: " " }] }),
    ).toBe("Rue du Marché 12");
  });

  it("renvoie une chaîne vide quand le client n'a pas d'adresse", () => {
    expect(partnerBillingAddress(base)).toBe("");
  });
});
