/**
 * Durée de la session choisie à la connexion (« Rester connecté »).
 *
 * Les jetons restent dans `localStorage`, partagé entre les onglets. Quand la
 * session ne doit pas être conservée, un cookie sans date d'expiration sert de
 * témoin : le navigateur l'efface en se fermant, et son absence au chargement
 * suivant fait oublier les jetons. `sessionStorage` ne convient pas : il est
 * propre à un onglet, ouvrir une facture dans un nouvel onglet déconnecterait.
 */
const SESSION_ONLY_KEY = "erp-session-only";
const WITNESS = "erp_session_open=1";

const available = () =>
  typeof document !== "undefined" && typeof localStorage !== "undefined";

const witnessPresent = () =>
  document.cookie.split("; ").includes(WITNESS);

/** À appeler à chaque connexion réussie, avant d'enregistrer les jetons. */
export function rememberSession(remember: boolean): void {
  if (!available()) return;
  if (remember) {
    localStorage.removeItem(SESSION_ONLY_KEY);
    return;
  }
  document.cookie = `${WITNESS}; path=/; SameSite=Lax`;
  // Cookies refusés : sans témoin, chaque rechargement déconnecterait.
  if (witnessPresent()) localStorage.setItem(SESSION_ONLY_KEY, "1");
  else localStorage.removeItem(SESSION_ONLY_KEY);
}

/** Oublie les jetons d'une session non conservée dont le navigateur a été fermé. */
export function dropClosedSession(): void {
  if (!available()) return;
  if (localStorage.getItem(SESSION_ONLY_KEY) !== "1" || witnessPresent()) return;
  localStorage.removeItem("accessToken");
  localStorage.removeItem("refreshToken");
  localStorage.removeItem(SESSION_ONLY_KEY);
}
