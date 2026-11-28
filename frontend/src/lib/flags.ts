/**
 * Feature flags — activation progressive des lots d'interface.
 *
 * Chaque flag permet de livrer une fonctionnalité **sans casser** les écrans
 * non encore migrés (cf. plan d'implémentation, lot L0). La valeur est lue au
 * build par Next.js : les `process.env.NEXT_PUBLIC_*` doivent être référencés
 * **littéralement** (pas d'accès dynamique), sinon ils ne sont pas inlinés et
 * valent `undefined` dans le bundle navigateur.
 *
 * Valeurs reconnues comme « activé » : `1`, `true`, `yes`, `on` (insensible à
 * la casse). Tout le reste — variable absente comprise — vaut `false`.
 */

/** Nom de variable d'environnement de chaque flag. */
export const FEATURE_FLAG_ENV = {
  entityTable: "NEXT_PUBLIC_FEATURE_ENTITY_TABLE",
  documentSend: "NEXT_PUBLIC_FEATURE_DOC_SEND",
  documentShare: "NEXT_PUBLIC_FEATURE_DOC_SHARE",
  dunning: "NEXT_PUBLIC_FEATURE_DUNNING",
  i18n: "NEXT_PUBLIC_FEATURE_I18N",
} as const;

/** Identifiant de flag utilisable dans le code applicatif. */
export type FeatureFlag = keyof typeof FEATURE_FLAG_ENV;

/**
 * Valeurs lues au build.
 *
 * Les références sont volontairement statiques : Next.js remplace chaque
 * `process.env.NEXT_PUBLIC_X` par sa valeur au moment de la compilation.
 */
const RAW_FLAGS: Record<FeatureFlag, string | undefined> = {
  entityTable: process.env.NEXT_PUBLIC_FEATURE_ENTITY_TABLE,
  documentSend: process.env.NEXT_PUBLIC_FEATURE_DOC_SEND,
  documentShare: process.env.NEXT_PUBLIC_FEATURE_DOC_SHARE,
  dunning: process.env.NEXT_PUBLIC_FEATURE_DUNNING,
  i18n: process.env.NEXT_PUBLIC_FEATURE_I18N,
};

/** Valeurs reconnues comme activées. */
const TRUTHY = new Set(["1", "true", "yes", "on"]);

/**
 * Convertit une valeur d'environnement en booléen.
 *
 * `undefined`, chaîne vide, `0`, `false`, `no`, `off` → `false`.
 * Les espaces autour de la valeur sont ignorés.
 */
export function parseFlag(value: string | undefined | null): boolean {
  if (typeof value !== "string") return false;
  return TRUTHY.has(value.trim().toLowerCase());
}

/**
 * Indique si un flag est activé.
 *
 * @param flag identifiant du flag
 * @param overrides valeurs de remplacement (tests, rendu serveur)
 */
export function isFeatureEnabled(
  flag: FeatureFlag,
  overrides: Partial<Record<FeatureFlag, string | undefined>> = {},
): boolean {
  const raw = flag in overrides ? overrides[flag] : RAW_FLAGS[flag];
  return parseFlag(raw);
}

/** Liste les flags actifs — utile pour le diagnostic dans les paramètres. */
export function enabledFlags(): FeatureFlag[] {
  return (Object.keys(FEATURE_FLAG_ENV) as FeatureFlag[]).filter((flag) =>
    isFeatureEnabled(flag),
  );
}
