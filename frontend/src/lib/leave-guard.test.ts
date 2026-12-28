import { internalLinkTarget } from "./leave-guard";

jest.mock("next/navigation", () => ({ useRouter: jest.fn() }));

const HERE = "https://erp.test/dashboard/sales/quotes/new?id=8";

function click(href: string | null, extra: Partial<MouseEvent> = {}, link: object = {}) {
  const anchor = href && { href, target: "", hasAttribute: () => false, ...link };
  return {
    button: 0,
    target: { closest: () => anchor },
    ...extra,
  } as unknown as MouseEvent;
}

beforeAll(() => {
  Object.assign(globalThis, { window: { location: new URL(HERE) } });
});

describe("internalLinkTarget", () => {
  it("retient un lien vers une autre page de l'application", () => {
    expect(internalLinkTarget(click("https://erp.test/dashboard/contacts?role=client"))).toBe(
      "/dashboard/contacts?role=client",
    );
  });

  it("laisse passer ce qui ne quitte pas la page", () => {
    expect(internalLinkTarget(click(null))).toBeNull();
    expect(internalLinkTarget(click(`${HERE}#notes`))).toBeNull();
    expect(internalLinkTarget(click("https://wa.me/225"))).toBeNull();
    expect(internalLinkTarget(click("https://erp.test/x", { ctrlKey: true }))).toBeNull();
    expect(internalLinkTarget(click("https://erp.test/x", {}, { target: "_blank" }))).toBeNull();
    expect(internalLinkTarget(click("https://erp.test/x", {}, { hasAttribute: () => true }))).toBeNull();
  });
});
