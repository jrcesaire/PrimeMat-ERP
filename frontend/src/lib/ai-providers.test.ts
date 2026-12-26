import { AI_PROVIDERS, OTHER_PROVIDER, providerOf } from "./ai-providers";

describe("providerOf", () => {
  it("retrouve chaque fournisseur proposé à partir de ses réglages", () => {
    for (const p of AI_PROVIDERS) expect(providerOf(p.apiFormat, p.baseUrl)).toBe(p.key);
  });
  it("classe toute autre adresse dans « autre »", () => {
    expect(providerOf("openai", "http://192.168.1.20:8000/v1")).toBe(OTHER_PROVIDER);
    expect(providerOf("openai", "")).toBe(OTHER_PROVIDER);
  });
});
