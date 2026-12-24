/**
 * Garde-fou du mode sombre — **contrat inversé** (lot L4).
 *
 * Avant, le mode sombre tenait grâce à ~200 lignes de surcharges `!important`
 * qui rattrapaient les couleurs codées en dur. Désormais chaque composant est
 * écrit avec les jetons (`bg-surface`, `text-ink`, `border-line`, `*-soft`), et
 * le CSS global ne contient plus aucune surcharge d'utilitaire.
 *
 * Ce test vérifie donc l'inverse de l'ancien : l'absence de dette, et non sa
 * présence. Il lit les sources, il ne rend rien.
 */
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

const frontend = join(__dirname, "..", "..");
const read = (relative: string) => readFileSync(join(frontend, relative), "utf8");

const config = read("tailwind.config.js");
const css = read("src/app/globals.css");

/** Fichiers `.ts`/`.tsx` du dossier `src`. */
function sourceFiles(dir: string): string[] {
  const out: string[] = [];
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) out.push(...sourceFiles(full));
    else if (/\.(ts|tsx)$/.test(entry)) out.push(full);
  }
  return out;
}

const SRC = join(frontend, "src");

/**
 * Couleurs codées en dur interdites : familles numérotées de Tailwind.
 * `text-white` reste autorisé (texte sur aplat), `bg-white` ne l'est plus ;
 * les voiles de modale translucides (`bg-black/40`) sont tolérés.
 */
const COULEUR_INTERDITE =
  /(?<![\w-])(?:bg-white|bg-black(?!\/)|(?:bg|text|border|divide|ring|from|to|via)-(?:gray|slate|zinc|neutral|stone|red|rose|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink)-\d{2,3})(?![\w-])/;

describe("mode sombre", () => {
  it("n'écrit jamais en blanc sur `bg-ink`, qui devient presque blanc en sombre", () => {
    const fautifs = sourceFiles(SRC).filter(
      (file) =>
        !file.endsWith("dark-mode.test.ts") &&
        /\bbg-ink(?!\/)[^"'`\n]*\btext-white\b/.test(readFileSync(file, "utf8")),
    );
    expect(fautifs).toEqual([]);
  });

  it("est piloté par la classe `dark`, pas par la préférence système", () => {
    expect(config).toMatch(/darkMode:\s*["']class["']/);
    expect(css).not.toContain("prefers-color-scheme");
  });

  it("ne contient plus aucune surcharge d'utilitaire ni `!important`", () => {
    expect(css).not.toMatch(/\.dark\s+\.bg-/);
    expect(css).not.toMatch(
      /\.dark\s+\.text-(gray|slate|zinc|neutral|red|green|blue|amber)/,
    );
    // Aucun `!important` dans une déclaration (le mot reste cité en commentaire).
    expect(css).not.toMatch(/!important\s*;/i);
  });

  it("conserve les règles de contraste des textes d'état (sans `!important`)", () => {
    for (const jeton of ["success", "warning", "info", "danger", "primary"]) {
      expect(css).toContain(`.dark .text-${jeton}`);
    }
    for (const variable of [
      "--success-text",
      "--warning-text",
      "--danger-text",
      "--info-text",
    ]) {
      expect(css).toContain(variable);
    }
  });

  it("n'utilise aucune couleur codée en dur dans les composants", () => {
    const fautifs: string[] = [];
    for (const file of sourceFiles(SRC)) {
      // Le présent test contient les motifs interdits dans son expression.
      if (file.endsWith("dark-mode.test.ts")) continue;
      const content = readFileSync(file, "utf8");
      content.split(/\r?\n/).forEach((line, index) => {
        if (COULEUR_INTERDITE.test(line)) {
          fautifs.push(`${file.replace(frontend, "")}:${index + 1}`);
        }
      });
    }
    expect(fautifs).toEqual([]);
  });
});
