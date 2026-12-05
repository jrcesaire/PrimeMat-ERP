/**
 * Stockage de session de la console.
 *
 * Les clés sont **préfixées** (`admin.*`) : la console est servie sur une
 * origine distincte en production, mais en développement elle partage
 * `localhost` avec l'ERP (ports différents ⇒ `localStorage` différent, mais le
 * préfixe protège aussi d'une éventuelle bascule de configuration). Aucun jeton
 * de l'ERP n'est jamais lu ni écrit par la console (Q-13).
 */
import type { Token } from "@/lib/types";

export const ACCESS_TOKEN_KEY = "admin.accessToken";
export const REFRESH_TOKEN_KEY = "admin.refreshToken";

export function setTokens(token: Token): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(ACCESS_TOKEN_KEY, token.access_token);
  localStorage.setItem(REFRESH_TOKEN_KEY, token.refresh_token);
}

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function clearTokens(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
}

export function isAuthenticated(): boolean {
  return getAccessToken() !== null;
}
