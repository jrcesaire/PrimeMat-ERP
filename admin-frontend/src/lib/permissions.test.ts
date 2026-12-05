/** Tests de la matrice de permissions (logique pure). */
import {
  ACTION_ORDER,
  MODULE_ORDER,
  SCREEN_ACCESS,
  actionLabel,
  buildMatrix,
  describePermission,
  moduleIds,
  moduleState,
  resourceLabel,
  selectionCount,
  splitScreens,
  toggleModule,
  togglePermission,
  type PermissionItem,
} from "./permissions";

const SAMPLE: PermissionItem[] = [
  { id: 1, resource: "product", action: "view" },
  { id: 2, resource: "product", action: "create" },
  { id: 3, resource: "product", action: "edit" },
  { id: 4, resource: "partner", action: "view" },
  { id: 5, resource: "invoice", action: "view" },
  { id: 6, resource: "invoice", action: "create" },
  { id: 7, resource: "invoice", action: "cancel" },
  { id: 8, resource: "admin", action: "view" },
];

describe("buildMatrix", () => {
  const matrix = buildMatrix(SAMPLE);

  it("groupe les ressources par module", () => {
    expect(matrix.modules.map((entry) => entry.key)).toEqual([
      "administration",
      "catalogue",
      "contacts",
      "facturation",
    ]);
  });

  it("respecte l'ordre des modules déclaré", () => {
    const ranks = matrix.modules.map((entry) =>
      (MODULE_ORDER as readonly string[]).indexOf(entry.key),
    );
    expect([...ranks].sort((a, b) => a - b)).toEqual(ranks);
  });

  it("ordonne les colonnes selon ACTION_ORDER", () => {
    const ranks = matrix.actions.map((action) =>
      (ACTION_ORDER as readonly string[]).indexOf(action),
    );
    expect([...ranks].sort((a, b) => a - b)).toEqual(ranks);
    expect(matrix.actions[0]).toBe("view");
  });

  it("place une action inconnue à la fin, sans la perdre", () => {
    const withNew = buildMatrix([
      ...SAMPLE,
      { id: 99, resource: "invoice", action: "zzz_nouveau" },
    ]);
    expect(withNew.actions.at(-1)).toBe("zzz_nouveau");
  });

  it("classe une ressource inconnue dans un module « autre », en dernier", () => {
    const withUnknown = buildMatrix([
      ...SAMPLE,
      { id: 98, resource: "ressource_inconnue", action: "view" },
    ]);
    const other = withUnknown.modules.find((entry) => entry.key === "autre");
    expect(other?.rows[0]?.resource).toBe("ressource_inconnue");
    expect(withUnknown.modules.at(-1)?.key).toBe("autre");
  });

  it("indexe chaque cellule par action", () => {
    const catalogue = matrix.modules.find((entry) => entry.key === "catalogue");
    expect(catalogue?.rows[0].cells.view.id).toBe(1);
    expect(catalogue?.rows[0].cells.create.id).toBe(2);
    expect(catalogue?.rows[0].cells.delete).toBeUndefined();
  });

  it("ne perd aucune permission", () => {
    const total = matrix.modules.reduce(
      (sum, entry) => sum + moduleIds(entry).length,
      0,
    );
    expect(total).toBe(SAMPLE.length);
  });
});

describe("moduleState", () => {
  const matrix = buildMatrix(SAMPLE);
  const catalogue = matrix.modules.find((entry) => entry.key === "catalogue")!;

  it("« none » quand rien n'est coché", () => {
    expect(moduleState(catalogue, new Set())).toBe("none");
  });

  it("« partial » quand une partie est cochée", () => {
    expect(moduleState(catalogue, new Set([1]))).toBe("partial");
  });

  it("« all » quand tout est coché", () => {
    expect(moduleState(catalogue, new Set([1, 2, 3]))).toBe("all");
  });
});

describe("toggleModule", () => {
  const matrix = buildMatrix(SAMPLE);
  const catalogue = matrix.modules.find((entry) => entry.key === "catalogue")!;

  it("coche tout le module sans perdre le reste", () => {
    expect(toggleModule(catalogue, new Set([5]), true)).toEqual([1, 2, 3, 5]);
  });

  it("décoche tout le module sans toucher au reste", () => {
    expect(toggleModule(catalogue, new Set([1, 2, 3, 5, 6]), false)).toEqual([5, 6]);
  });
});

describe("togglePermission", () => {
  it("ajoute en gardant l'ordre", () => {
    expect(togglePermission(new Set([3]), 1)).toEqual([1, 3]);
  });

  it("retire", () => {
    expect(togglePermission(new Set([1, 3]), 3)).toEqual([1]);
  });
});

describe("selectionCount", () => {
  it("compte les permissions cochées", () => {
    const matrix = buildMatrix(SAMPLE);
    expect(selectionCount(matrix, new Set([1, 2, 5]))).toEqual({
      selected: 3,
      total: 8,
    });
  });
});

describe("splitScreens", () => {
  it("ouvre le tableau de bord à tout le monde", () => {
    const { opened } = splitScreens(new Set());
    expect(opened.map((screen) => screen.key)).toEqual(["dashboard"]);
  });

  it("ouvre les écrans dont la permission est détenue", () => {
    const { opened, closed } = splitScreens(
      new Set(["product:view", "invoice:view"]),
    );
    const keys = opened.map((screen) => screen.key);
    expect(keys).toContain("catalogue");
    expect(keys).toContain("invoicing");
    expect(closed.map((screen) => screen.key)).toContain("contacts");
  });

  it("conserve l'ordre de déclaration", () => {
    const all = SCREEN_ACCESS.map(
      (screen) => screen.permission,
    ).filter((code): code is string => Boolean(code));
    const { opened } = splitScreens(new Set(all));
    expect(opened).toHaveLength(SCREEN_ACCESS.length);
  });

  it("n'ouvre la console qu'avec admin:view", () => {
    const without = splitScreens(new Set(["role:view"]));
    expect(without.opened.map((screen) => screen.key)).not.toContain("console");
    const withAdmin = splitScreens(new Set(["admin:view"]));
    expect(withAdmin.opened.map((screen) => screen.key)).toContain("console");
  });
});

describe("libellés", () => {
  it("traduit les ressources connues", () => {
    expect(resourceLabel("product")).toBe("Produits");
  });

  it("retombe sur le code brut pour une ressource inconnue", () => {
    expect(resourceLabel("inconnue")).toBe("inconnue");
  });

  it("traduit les actions connues", () => {
    expect(actionLabel("view")).toBe("Consulter");
    expect(actionLabel("inconnue")).toBe("inconnue");
  });

  it("décrit une permission en français", () => {
    expect(describePermission({ id: 1, resource: "product", action: "view" })).toBe(
      "Consulter — produits",
    );
  });
});

