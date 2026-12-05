/**
 * Règles du changement de mot de passe — logique pure et testée.
 *
 * Le serveur reste seul juge (`400 wrong_password`, `400 same_password`, `422`
 * sur la longueur) ; ces fonctions servent à **prévenir avant l'appel** : un
 * formulaire qui n'explique rien oblige à deviner.
 */

/** Longueur minimale, identique à `ChangePasswordRequest.new_password`. */
export const PASSWORD_MIN_LENGTH = 8;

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

/** Indice de robustesse, sans prétendre mesurer une entropie. */
export function passwordStrength(password: string): {
  score: 0 | 1 | 2 | 3;
  label: string;
} {
  if (!password) return { score: 0, label: "—" };
  let score = 0;
  if (password.length >= PASSWORD_MIN_LENGTH) score += 1;
  if (password.length >= 12) score += 1;
  const families = [/[a-z]/, /[A-Z]/, /[0-9]/, /[^A-Za-z0-9]/].filter((pattern) =>
    pattern.test(password),
  ).length;
  if (families >= 3) score += 1;
  const bounded = Math.min(score, 3) as 0 | 1 | 2 | 3;
  return {
    score: bounded,
    label: ["—", "faible", "moyen", "solide"][bounded],
  };
}
