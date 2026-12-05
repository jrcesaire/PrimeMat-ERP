/**
 * Changement de mot de passe imposé — logique pure, testable hors React.
 *
 * Le serveur fait foi : tant que `users.must_change_password` est vrai, toutes
 * les routes répondent `403 password_change_required` sauf
 * `/core/auth/change-password`, `/core/auth/me` et `/core/auth/logout`.
 *
 * Ces fonctions ne servent qu'à **aiguiller l'interface** : sans elles, un
 * utilisateur créé par un administrateur (cas courant — la plupart des comptes
 * sont destinés à l'ERP, pas à la console) tomberait sur des écrans vides ou en
 * erreur au lieu de l'écran qui lui permet de continuer.
 */

/** Écran de changement de mot de passe. */
export const PASSWORD_CHANGE_PATH = "/change-password";

/** Écrans qui restent affichables quand la contrainte est posée. */
export const PASSWORD_CHANGE_EXEMPT_PATHS: readonly string[] = [
  PASSWORD_CHANGE_PATH,
  "/login",
];

/** Longueur minimale, identique à `ChangePasswordRequest.new_password`. */
export const PASSWORD_MIN_LENGTH = 8;

/** Profil minimal suffisant pour décider de l'aiguillage. */
export interface PasswordScope {
  must_change_password?: boolean;
}

/** Le compte porte-t-il un mot de passe provisoire non changé ? */
export function mustChangePassword(user: PasswordScope | null | undefined): boolean {
  return user?.must_change_password === true;
}

/**
 * Faut-il renvoyer cet utilisateur vers l'écran de changement ?
 *
 * Vrai quand la contrainte est posée et que la page courante n'est pas l'un des
 * écrans admis. La comparaison tolère les barres obliques finales et les
 * sous-chemins (`/login/`), mais reste stricte sur le reste : on ne veut pas
 * exempter par erreur une page métier.
 */
export function shouldForcePasswordChange(
  user: PasswordScope | null | undefined,
  pathname: string | null | undefined,
): boolean {
  if (!mustChangePassword(user)) return false;
  if (!pathname) return false;
  const normalized = pathname.replace(/\/+$/, "") || "/";
  return !PASSWORD_CHANGE_EXEMPT_PATHS.some(
    (path) => normalized === path || normalized.startsWith(`${path}/`),
  );
}

/** Message d'erreur du formulaire, ou `null` si tout est bon. */
export function passwordError(
  currentPassword: string,
  newPassword: string,
  confirmation: string,
): string | null {
  if (!currentPassword) return "Saisissez votre mot de passe actuel.";
  if (newPassword.length < PASSWORD_MIN_LENGTH) {
    return `Le nouveau mot de passe doit contenir au moins ${PASSWORD_MIN_LENGTH} caractères.`;
  }
  if (newPassword === currentPassword) {
    return "Le nouveau mot de passe doit être différent de l'actuel.";
  }
  if (newPassword !== confirmation) {
    return "La confirmation ne correspond pas au nouveau mot de passe.";
  }
  return null;
}
