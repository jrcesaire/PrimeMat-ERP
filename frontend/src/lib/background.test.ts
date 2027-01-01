import { readFileSync } from "node:fs";
import { join } from "node:path";

import { backgroundVeils, DARK, LIGHT, veilOpacity } from "./background";

const css = readFileSync(join(__dirname, "../app/globals.css"), "utf8");

/** Bloc de jetons d'un sélecteur de l'affichage Atelier. */
function tokens(selector: string): Record<string, string> {
  const start = css.indexOf(`\n${selector} {`);
  expect(start).toBeGreaterThan(-1);
  const block = css.slice(start, css.indexOf("}", start));
  return Object.fromEntries(
    [...block.matchAll(/--([\w-]+):\s*([^;]+);/g)].map((m) => [m[1], m[2]]),
  );
}

function rgb(hsl: string): number[] {
  const [h, s, l] = hsl.split(" ").map(parseFloat);
  const a = (s / 100) * Math.min(l / 100, 1 - l / 100);
  return [0, 8, 4].map((n) => {
    const k = (n + h / 30) % 12;
    return 255 * (l / 100 - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)));
  });
}

function luminance(color: number[]): number {
  const [r, g, b] = color.map((v) => {
    const c = v / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: number[], b: number[]): number {
  const [low, high] = [luminance(a), luminance(b)].sort((x, y) => x - y);
  return (high + 0.05) / (low + 0.05);
}

const over = (gray: number, veil: number[], opacity: number) =>
  veil.map((v) => v * opacity + gray * (1 - opacity));

describe("lisibilité sur une image", () => {
  const light = tokens('html[data-display="atelier"]');
  const dark = { ...light, ...tokens('html.dark[data-display="atelier"]') };
  const TEXTS = ["ink", "muted", "faint", "link", "ok", "warn", "ko"];

  it.each([
    ["clair", light, LIGHT],
    ["sombre", dark, DARK],
  ])("garde 4,5:1 en mode %s, quelle que soit l'image", (_mode, palette, targets) => {
    for (const [zone, surface] of [["page", "canvas"], ["card", "surface"]] as const) {
      // Les états (succès, alerte, erreur) ne s'écrivent que dans les cartes.
      const texts = zone === "page" ? TEXTS.slice(0, 4) : TEXTS;
      for (let gray = 0; gray <= 255; gray += 5) {
        const opacity = veilOpacity(gray, targets[zone]);
        const behind = over(gray, rgb(palette[surface]), opacity);
        for (const text of texts) {
          const ratio = contrast(rgb(palette[text]), behind);
          if (ratio < 4.5) throw new Error(`${zone} ${text} gris ${gray} : ${ratio.toFixed(2)}`);
        }
      }
    }
  });
});

describe("backgroundVeils", () => {
  it("ne voile pas une image déjà adaptée, mais garde l'effet verre", () => {
    expect(backgroundVeils({ dark: 220, light: 240 })).toMatchObject({
      "--veil-light": "0",
      "--tint-light": "0.55",
    });
    expect(backgroundVeils({ dark: 5, light: 40 })).toMatchObject({
      "--veil-dark": "0",
      "--tint-dark": "0.55",
    });
  });

  it("voile davantage une image contraire au mode", () => {
    const veils = backgroundVeils({ dark: 0, light: 255 });
    expect(Number(veils["--veil-light"])).toBeGreaterThan(0.7);
    expect(Number(veils["--veil-dark"])).toBeGreaterThan(0.7);
    expect(Number(veils["--tint-light"])).toBeLessThan(0.9);
  });
});
