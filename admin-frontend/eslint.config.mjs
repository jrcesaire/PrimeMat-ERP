/**
 * Configuration ESLint (flat config) de la console.
 *
 * Mêmes règles que l'ERP (`next/core-web-vitals` + `next/typescript`) : une
 * console d'administration ne justifie pas un second référentiel de qualité.
 */
import { dirname } from "path";
import { fileURLToPath } from "url";

import { FlatCompat } from "@eslint/eslintrc";

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

const compat = new FlatCompat({ baseDirectory: __dirname });

const eslintConfig = [
  {
    ignores: [
      ".next/**",
      "node_modules/**",
      "coverage/**",
      "next-env.d.ts",
      "**/*.config.js",
    ],
  },
  ...compat.extends("next/core-web-vitals", "next/typescript"),
  {
    rules: {
      // Libellés d'interface en français : apostrophes droites volontaires.
      "react/no-unescaped-entities": "off",
    },
  },
];

export default eslintConfig;
