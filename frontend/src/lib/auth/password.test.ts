/** Tests du changement de mot de passe imposé (Q-14) — côté ERP. */
import {
  PASSWORD_CHANGE_PATH,
  mustChangePassword,
  passwordError,
  shouldForcePasswordChange,
} from "./password";

describe("mustChangePassword", () => {
  it("faux sans profil ou sans drapeau", () => {
    expect(mustChangePassword(null)).toBe(false);
    expect(mustChangePassword(undefined)).toBe(false);
    expect(mustChangePassword({})).toBe(false);
    expect(mustChangePassword({ must_change_password: false })).toBe(false);
  });

  it("vrai quand le serveur a posé le drapeau", () => {
    expect(mustChangePassword({ must_change_password: true })).toBe(true);
  });
});

describe("shouldForcePasswordChange", () => {
  const flagged = { must_change_password: true };
  const normal = { must_change_password: false };

  it("ne force rien pour un compte au mot de passe choisi", () => {
    expect(shouldForcePasswordChange(normal, "/dashboard")).toBe(false);
    expect(shouldForcePasswordChange(null, "/dashboard")).toBe(false);
  });

  it("force sur les écrans métier, y compris en profondeur", () => {
    expect(shouldForcePasswordChange(flagged, "/")).toBe(true);
    expect(shouldForcePasswordChange(flagged, "/dashboard")).toBe(true);
    expect(shouldForcePasswordChange(flagged, "/dashboard/ventes/devis/12")).toBe(true);
    expect(shouldForcePasswordChange(flagged, "/select-agency")).toBe(true);
  });

  it("laisse passer l'écran de changement (sinon boucle infinie)", () => {
    expect(shouldForcePasswordChange(flagged, PASSWORD_CHANGE_PATH)).toBe(false);
    expect(shouldForcePasswordChange(flagged, `${PASSWORD_CHANGE_PATH}/`)).toBe(false);
  });

  it("laisse passer la connexion", () => {
    expect(shouldForcePasswordChange(flagged, "/login")).toBe(false);
  });

  it("n'exempte pas une page dont le nom commence pareil", () => {
    expect(shouldForcePasswordChange(flagged, "/change-password-foo")).toBe(true);
    expect(shouldForcePasswordChange(flagged, "/login-help")).toBe(true);
  });

  it("tolère un chemin absent", () => {
    expect(shouldForcePasswordChange(flagged, null)).toBe(false);
  });
});

describe("passwordError", () => {
  it("exige le mot de passe actuel", () => {
    expect(passwordError("", "MonNouveau123!", "MonNouveau123!")).toMatch(/actuel/);
  });

  it("impose la longueur minimale du serveur", () => {
    expect(passwordError("Ancien123", "court", "court")).toMatch(/au moins 8/);
  });

  it("refuse un nouveau mot de passe identique", () => {
    expect(passwordError("MonNouveau123!", "MonNouveau123!", "MonNouveau123!")).toMatch(
      /différent/,
    );
  });

  it("exige une confirmation identique", () => {
    expect(passwordError("Ancien123", "MonNouveau123!", "Autre123!")).toMatch(
      /confirmation/,
    );
  });

  it("accepte un formulaire correct", () => {
    expect(passwordError("Ancien123", "MonNouveau123!", "MonNouveau123!")).toBeNull();
  });
});
