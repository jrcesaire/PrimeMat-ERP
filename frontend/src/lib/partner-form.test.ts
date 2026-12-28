import {
  emptyPartnerForm,
  partnerFormError,
  partnerFormValues,
  partnerPayload,
} from "@/lib/partner-form";
import type { Partner } from "@/lib/types";

describe("formulaire tiers", () => {
  const base = { ...emptyPartnerForm("supplier"), name: " CIMAF " };

  it("déduit le rôle de la nature choisie", () => {
    expect(partnerPayload(base, false).role).toBe("supplier");
    expect(partnerPayload({ ...base, both: true }, false).role).toBe("both");
    expect(partnerPayload({ ...base, kind: "client" }, false).role).toBe("client");
    expect(partnerPayload({ ...base, kind: "client", both: true }, false).role).toBe("both");
    expect(partnerPayload({ ...base, kind: "other", both: true }, false).role).toBe("other");
  });

  it("n'envoie que les comptes de la nature choisie", () => {
    const all = {
      ...base,
      customerAccount: "4111001",
      supplierAccount: "4011001",
      otherAccount: "4711001",
      otherType: "Bailleur",
    };
    expect(partnerPayload(all, false)).toMatchObject({
      name: "CIMAF", customer_account: "", supplier_account: "4011001", other_account: "",
    });
    expect(partnerPayload({ ...all, kind: "other" }, false)).toMatchObject({
      customer_account: "", supplier_account: "", other_account: "4711001", other_type: "Bailleur",
    });
  });

  it("omet un champ vide à la création, l'efface en modification", () => {
    expect(partnerPayload(base, false).phone).toBeUndefined();
    expect(partnerPayload(base, false).addresses).toBeUndefined();
    expect(partnerPayload(base, true).phone).toBe("");
  });

  it("envoie l'adresse avec la ville, et relit l'adresse principale", () => {
    expect(partnerPayload({ ...base, street: " Rue 12 " }, false).addresses).toEqual([
      { address_type: "main", line_1: "Rue 12", city: "" },
    ]);
    const partner = {
      name: "Koffi", role: "client",
      addresses: [{ city: "Man" }, { line_1: "Rue 12", city: "Abidjan", is_primary: true }],
    } as unknown as Partner;
    expect(partnerFormValues(partner)).toMatchObject({ street: "Rue 12", city: "Abidjan" });
  });

  it("exige le type et le compte d'un autre tiers", () => {
    const other = { ...base, kind: "other" as const };
    expect(partnerFormError({ ...base, name: " " }, false)).toMatch(/nom/);
    expect(partnerFormError(base, false)).toBeNull();
    expect(partnerFormError(other, false)).toMatch(/type/);
    expect(partnerFormError({ ...other, otherType: "Associé" }, false)).toMatch(/compte/);
    expect(partnerFormError({ ...other, otherType: "Associé" }, true)).toBeNull();
  });

  it("relit une fiche existante", () => {
    const partner = {
      name: "Koffi", role: "other", other_type: "Associé", other_account: "4621001",
      payment_terms_days: 0, addresses: [{ city: "Bouaké" }],
    } as unknown as Partner;
    expect(partnerFormValues(partner)).toMatchObject({
      kind: "other", both: false, otherType: "Associé", otherAccount: "4621001",
      paymentTerms: "0", city: "Bouaké", phone: "",
    });
    expect(partnerFormValues({ ...partner, role: "both" })).toMatchObject({
      kind: "client", both: true,
    });
  });
});
