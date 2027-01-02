import {
  asNomenclatureMap,
  dateSuffix,
  nextReference,
  previewReference,
  type DocNomenclature,
} from "./useNomenclature";

const VALID = {
  quote: {
    prefix: "DEV",
    padding: 6,
    reset: "year",
    suffix_type: "none",
    suffix_custom: "",
  },
} as const;

describe("asNomenclatureMap", () => {
  it("conserve un objet JSON valide et ses règles personnalisées", () => {
    expect(asNomenclatureMap(VALID)).toEqual(VALID);
    expect(asNomenclatureMap({ custom: VALID.quote })).toEqual({
      custom: VALID.quote,
    });
  });

  it.each([1, 2])("décode une chaîne JSON encodée %i fois", (times) => {
    let raw: unknown = VALID;
    for (let index = 0; index < times; index += 1) {
      raw = JSON.stringify(raw);
    }
    expect(asNomenclatureMap(raw)).toEqual(VALID);
  });

  it("ignore une map de caractères indexés, même doublement encodée", () => {
    const corrupted = { "0": "{", "1": '"', "2": "0" };
    expect(asNomenclatureMap(corrupted)).toEqual({});
    expect(asNomenclatureMap(JSON.stringify(JSON.stringify(corrupted)))).toEqual(
      {},
    );
  });

  it.each([null, undefined, "", "{cassé", "texte", 42, [], ["quote"]])(
    "retourne un objet vide pour une valeur inexploitable (%j)",
    (value) => {
      expect(asNomenclatureMap(value)).toEqual({});
    },
  );
});

describe("prochaine référence", () => {
  const now = new Date(2027, 0, 2);
  const saved: DocNomenclature = {
    prefix: "DEV",
    padding: 6,
    reset: "year",
    suffix_type: "custom",
    suffix_custom: "26",
    suffix_position: "after",
  };
  const state = { next: "DEV-GEA-000008-26", lastNumber: 7, code: "GEA" };

  it("compose les suffixes datés comme le serveur", () => {
    expect(dateSuffix("mmaa", now)).toBe("0127");
    expect(
      previewReference({ ...saved, suffix_type: "aaaa" }, { code: "GEA", number: 8, now }),
    ).toBe("DEV-GEA-000008-2027");
  });

  it("garde la référence du serveur tant que rien ne change", () => {
    expect(nextReference(saved, { ...saved }, state)).toEqual({
      reference: "DEV-GEA-000008-26",
      changed: false,
    });
  });

  it("suit le suffixe choisi avant l'enregistrement, sans perdre le numéro", () => {
    expect(nextReference(saved, { ...saved, suffix_type: "aaaa" }, state)).toEqual({
      reference: `DEV-GEA-000008-${new Date().getFullYear()}`,
      changed: true,
    });
    expect(nextReference(saved, { ...saved, suffix_type: "none" }, state).reference).toBe(
      "DEV-GEA-000008",
    );
  });

  it("place le suffixe avant la série et retrouve le numéro", () => {
    const before: DocNomenclature = { ...saved, suffix_position: "before" };
    expect(nextReference(saved, before, state).reference).toBe("DEV-GEA-26-000008");
    expect(
      nextReference(before, { ...before, suffix_type: "none" }, {
        ...state,
        next: "DEV-GEA-26-000008",
      }).reference,
    ).toBe("DEV-GEA-000008");
  });

  it("repart à 1 quand la réinitialisation change, sauf « Jamais »", () => {
    expect(nextReference(saved, { ...saved, reset: "month" }, state).reference).toBe(
      "DEV-GEA-000001-26",
    );
    expect(nextReference(saved, { ...saved, reset: "never" }, state).reference).toBe(
      "DEV-GEA-000008-26",
    );
  });
});
