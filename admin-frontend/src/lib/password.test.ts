/** Tests du formulaire de changement de mot de passe. */
import { PASSWORD_MIN_LENGTH, passwordError, passwordStrength } from "./password";

describe("passwordError", () => {
  it("exige le mot de passe actuel", () => {
    expect(passwordError("", "MonNouveau123!", "MonNouveau123!")).toMatch(/actuel/);
  });

  it("impose la longueur minimale du serveur", () => {
    const short = "a".repeat(PASSWORD_MIN_LENGTH - 1);
    expect(passwordError("Ancien123", short, short)).toMatch(/au moins 8/);
  });

  it("refuse un nouveau mot de passe identique à l'ancien", () => {
    expect(passwordError("MonNouveau123!", "MonNouveau123!", "MonNouveau123!")).toMatch(
      /différent/,
    );
  });

  it("exige une confirmation identique", () => {
    expect(passwordError("Ancien123", "MonNouveau123!", "AutreChose123!")).toMatch(
      /confirmation/,
    );
  });

  it("accepte un formulaire correct", () => {
    expect(passwordError("Ancien123", "MonNouveau123!", "MonNouveau123!")).toBeNull();
  });
});

describe("passwordStrength", () => {
  it("ne prétend rien sur un champ vide", () => {
    expect(passwordStrength("")).toEqual({ score: 0, label: "—" });
  });

  it("progresse avec la longueur et la variété", () => {
    expect(passwordStrength("court").score).toBe(0);
    expect(passwordStrength("motdepasse").score).toBe(1);
    expect(passwordStrength("MotDePasse12").score).toBeGreaterThanOrEqual(2);
    expect(passwordStrength("MotDePasse12!").score).toBe(3);
  });

  it("plafonne à 3", () => {
    expect(passwordStrength("UnePhraseTrèsLongue12!@#").score).toBe(3);
  });
});
