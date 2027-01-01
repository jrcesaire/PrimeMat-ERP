/**
 * Police des fenêtres d'impression ouvertes par l'ERP.
 *
 * Une fenêtre vide n'hérite pas des polices de la page. On y recopie donc la
 * règle `@font-face` d'Open Sans déjà chargée par l'application : le navigateur
 * réutilise son fichier en cache, rien n'est téléchargé à chaque ticket.
 */
export function openSansFaceCss(): string {
  const family = getComputedStyle(document.body)
    .getPropertyValue("--font-open-sans")
    .split(",")[0]
    .trim()
    .replace(/["']/g, "");
  if (!family) return "";

  for (const sheet of Array.from(document.styleSheets)) {
    let rules: CSSRuleList;
    try {
      rules = sheet.cssRules;
    } catch {
      continue; // feuille d'une autre origine : illisible, sans intérêt ici
    }
    for (const rule of Array.from(rules)) {
      const style = (rule as CSSFontFaceRule).style;
      if (!rule.cssText.startsWith("@font-face") || !style) continue;
      const name = style.getPropertyValue("font-family").replace(/["']/g, "").trim();
      const url = /url\(["']?([^"')]+)["']?\)/.exec(style.getPropertyValue("src"))?.[1];
      if (name !== family || !url) continue;
      const href = new URL(url, sheet.href ?? document.baseURI).href;
      return `@font-face{font-family:"Open Sans";font-weight:300 800;src:url("${href}") format("woff2")}`;
    }
  }
  return "";
}

/** Ajoute la police au début de la première balise `<style>` du document. */
export function withOpenSans(html: string): string {
  const css = openSansFaceCss();
  return css ? html.replace("<style>", () => `<style>${css}`) : html;
}

/** Attend les polices de la fenêtre, sans jamais bloquer l'impression. */
export async function printFontsReady(win: Window): Promise<void> {
  const fonts = win.document.fonts;
  if (!fonts) return;
  await Promise.race([
    Promise.all([fonts.load('400 12px "Open Sans"'), fonts.load('700 12px "Open Sans"')]).catch(
      () => undefined,
    ),
    new Promise((resolve) => setTimeout(resolve, 2000)),
  ]);
}
