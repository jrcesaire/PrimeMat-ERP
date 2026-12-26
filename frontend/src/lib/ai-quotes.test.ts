import { cutsLabel, fileProblem, parseCuts, parseQuantity } from "./ai-quotes";

describe("fileProblem", () => {
  it("accepte photos et documents, sans tenir compte de la casse", () => {
    expect(fileProblem({ name: "Liste.JPG", size: 10 }, 10)).toBeNull();
    expect(fileProblem({ name: "devis.pdf", size: 10 }, 10)).toBeNull();
  });
  it("refuse les autres formats et les fichiers trop lourds", () => {
    expect(fileProblem({ name: "virus.exe", size: 10 }, 10)).toMatch(/Format/);
    expect(fileProblem({ name: "sans-extension", size: 10 }, 10)).toMatch(/Format/);
    expect(fileProblem({ name: "a.pdf", size: 11 * 1024 * 1024 }, 10)).toMatch(/volumineux/);
  });
});

describe("coupes", () => {
  it("lit plusieurs longueurs, avec virgule décimale", () => {
    expect(parseCuts("20x6 + 5 × 4,5 m")).toEqual([
      { quantity: 20, length: 6 },
      { quantity: 5, length: 4.5 },
    ]);
  });
  it("refuse une saisie incomplète", () => {
    for (const text of ["", "20", "0x6", "20x0", "20x6 + abc"]) expect(parseCuts(text)).toBeNull();
  });
  it("relit ce qu'elle affiche", () => {
    const cuts = [{ quantity: 20, length: 6 }, { quantity: 5, length: 4.5 }];
    expect(parseCuts(cutsLabel(cuts))).toEqual(cuts);
  });
});

describe("parseQuantity", () => {
  it("lit le format français et refuse zéro ou du texte", () => {
    expect(parseQuantity("1 200,5")).toBe(1200.5);
    for (const text of ["", "0", "-3", "dix"]) expect(parseQuantity(text)).toBeNull();
  });
});
