/**
 * Tests de la préférence d'affichage (lot L1-bis).
 */
import {
  DEFAULT_VIEW,
  nextView,
  parseView,
  readStoredView,
  viewStorageKey,
  writeStoredView,
} from "./view-preference";

/** Faux stockage en mémoire, pour tester sans navigateur. */
function memoryStorage(initial: Record<string, string> = {}) {
  const data = new Map(Object.entries(initial));
  return {
    data,
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => {
      data.set(key, value);
    },
  };
}

describe("parseView", () => {
  it("reconnaît les deux modes", () => {
    expect(parseView("table")).toBe("table");
    expect(parseView("cards")).toBe("cards");
  });

  it("ignore la casse et les espaces", () => {
    expect(parseView("  TABLE ")).toBe("table");
    expect(parseView("Cards")).toBe("cards");
  });

  it("accepte les libellés français et l'ancienne valeur grid", () => {
    expect(parseView("tableau")).toBe("table");
    expect(parseView("cartes")).toBe("cards");
    expect(parseView("grid")).toBe("cards");
  });

  it("retombe sur le défaut pour une valeur absente ou inconnue", () => {
    expect(parseView(null)).toBe(DEFAULT_VIEW);
    expect(parseView(undefined)).toBe(DEFAULT_VIEW);
    expect(parseView("")).toBe(DEFAULT_VIEW);
    expect(parseView("kanban")).toBe(DEFAULT_VIEW);
  });

  it("respecte le repli demandé", () => {
    expect(parseView(null, "table")).toBe("table");
    expect(parseView("kanban", "table")).toBe("table");
  });
});

describe("nextView", () => {
  it("bascule d'un mode à l'autre", () => {
    expect(nextView("cards")).toBe("table");
    expect(nextView("table")).toBe("cards");
  });
});

describe("viewStorageKey", () => {
  it("préfixe la ressource", () => {
    expect(viewStorageKey("contacts")).toBe("primat.view.contacts");
    expect(viewStorageKey(" contacts ")).toBe("primat.view.contacts");
  });
});

describe("readStoredView", () => {
  it("relit la valeur mémorisée", () => {
    const storage = memoryStorage({ "primat.view.contacts": "table" });
    expect(readStoredView("contacts", "cards", storage)).toBe("table");
  });

  it("applique le repli quand rien n'est mémorisé", () => {
    expect(readStoredView("contacts", "cards", memoryStorage())).toBe("cards");
  });

  it("applique le repli quand la valeur est illisible", () => {
    const storage = memoryStorage({ "primat.view.contacts": "kanban" });
    expect(readStoredView("contacts", "cards", storage)).toBe("cards");
  });

  it("ne casse pas si le stockage lève une exception", () => {
    const storage = {
      getItem: () => {
        throw new Error("bloqué");
      },
      setItem: () => undefined,
    };
    expect(readStoredView("contacts", "cards", storage)).toBe("cards");
  });
});

describe("writeStoredView", () => {
  it("mémorise la préférence sous la clé de la ressource", () => {
    const storage = memoryStorage();
    writeStoredView("catalogue", "table", storage);
    expect(storage.data.get("primat.view.catalogue")).toBe("table");
  });

  it("reste muet si le stockage refuse l'écriture", () => {
    const storage = {
      getItem: () => null,
      setItem: () => {
        throw new Error("quota");
      },
    };
    expect(() => writeStoredView("catalogue", "table", storage)).not.toThrow();
  });

  it("ne fait rien sans stockage disponible", () => {
    expect(() => writeStoredView("catalogue", "table", null)).not.toThrow();
  });
});
