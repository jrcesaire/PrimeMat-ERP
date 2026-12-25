import { publicQuoteUrls, whatsappLink } from "./quote-share";

const urls = { page: "https://erp.test/devis/abc", pdf: "https://erp.test/api/v1/pdf" };
const quote = { partner: "Awa & Fils", reference: "DEV-1", amount: 11800, urls };

test("adresse réglée dans les paramètres, sinon adresse courante", () => {
  const share = { base_url: "https://erp.test", path: "/devis/abc" };
  expect(publicQuoteUrls(share, "http://localhost:3000")?.page).toBe(urls.page);
  expect(publicQuoteUrls({ ...share, base_url: null }, "http://localhost:3000")?.page).toBe(
    "http://localhost:3000/devis/abc",
  );
  expect(publicQuoteUrls({ ...share, path: null }, "http://localhost:3000")).toBeNull();
});

test("lien WhatsApp avec numéro international et message complet", () => {
  const link = new URL(whatsappLink({ ...quote, phone: "+2250707070707" }));
  expect(link.pathname).toBe("/2250707070707");
  const text = link.searchParams.get("text");
  expect(text).toContain("Bonjour Awa & Fils,");
  expect(text).toContain(urls.page);
  expect(text).toContain(urls.pdf);
});

test("sans numéro, WhatsApp demande la conversation", () => {
  expect(whatsappLink({ ...quote, phone: null })).toMatch(/^https:\/\/wa\.me\/\?text=/);
});
