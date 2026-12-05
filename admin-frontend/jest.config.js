/**
 * Configuration Jest de la console.
 *
 * `next/jest` fournit la transformation SWC (TS/TSX) et la résolution de
 * l'alias `@/*` depuis `tsconfig.json`.
 *
 * Environnement `node` : les suites couvrent la **logique pure** (calcul des
 * délais, verrou d'inactivité, mise en forme des nombres, correspondance
 * route → entrée de navigation). Aucun composant n'est monté ici : la recette
 * visuelle est une passe manuelle documentée (plan §8, T-8.2 / T-8.3).
 */
const nextJest = require("next/jest");

const createJestConfig = nextJest({ dir: "./" });

/** @type {import('jest').Config} */
const customJestConfig = {
  testEnvironment: "node",
  clearMocks: true,
  testMatch: ["<rootDir>/src/**/*.test.ts", "<rootDir>/src/**/*.test.tsx"],
  collectCoverageFrom: ["src/lib/**/*.{ts,tsx}", "!src/lib/**/*.test.{ts,tsx}"],
  coverageDirectory: "coverage",
};

module.exports = createJestConfig(customJestConfig);
