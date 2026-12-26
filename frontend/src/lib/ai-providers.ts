/**
 * Fournisseurs d'IA proposés dans Paramètres › Assistant IA.
 *
 * Simples raccourcis de saisie : le serveur ne connaît que le format d'échange
 * et l'adresse, donc tout autre service compatible convient aussi.
 */
export type AiApiFormat = "openai" | "anthropic";

export interface AiProvider {
  key: string;
  label: string;
  apiFormat: AiApiFormat;
  baseUrl: string;
  /** Installé dans l'entreprise : aucune clé n'est nécessaire. */
  local?: boolean;
}

export const AI_PROVIDERS: AiProvider[] = [
  { key: "openai", label: "OpenAI (ChatGPT)", apiFormat: "openai", baseUrl: "https://api.openai.com/v1" },
  { key: "anthropic", label: "Anthropic (Claude)", apiFormat: "anthropic", baseUrl: "" },
  {
    key: "gemini",
    label: "Google (Gemini)",
    apiFormat: "openai",
    baseUrl: "https://generativelanguage.googleapis.com/v1beta/openai",
  },
  { key: "mistral", label: "Mistral AI", apiFormat: "openai", baseUrl: "https://api.mistral.ai/v1" },
  { key: "deepseek", label: "DeepSeek", apiFormat: "openai", baseUrl: "https://api.deepseek.com/v1" },
  { key: "groq", label: "Groq", apiFormat: "openai", baseUrl: "https://api.groq.com/openai/v1" },
  { key: "openrouter", label: "OpenRouter", apiFormat: "openai", baseUrl: "https://openrouter.ai/api/v1" },
  {
    key: "ollama",
    label: "Ollama (modèle local)",
    apiFormat: "openai",
    baseUrl: "http://host.docker.internal:11434/v1",
    local: true,
  },
  {
    key: "lmstudio",
    label: "LM Studio (modèle local)",
    apiFormat: "openai",
    baseUrl: "http://host.docker.internal:1234/v1",
    local: true,
  },
];

/** Choix « autre » : l'adresse est saisie à la main. */
export const OTHER_PROVIDER = "other";

/** Fournisseur correspondant aux réglages enregistrés. */
export function providerOf(apiFormat: AiApiFormat, baseUrl: string): string {
  if (apiFormat === "anthropic") return "anthropic";
  return AI_PROVIDERS.find((p) => p.baseUrl && p.baseUrl === baseUrl)?.key ?? OTHER_PROVIDER;
}
