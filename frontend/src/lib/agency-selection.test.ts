/**
 * Tests de l'aiguillage après connexion (multi-établissement).
 */
import {
  AGENCY_SELECTION_PATH,
  COMPANY_SETUP_PATH,
  isAgencyPending,
  resolvePostLoginRoute,
  shouldLeaveAgencySelection,
} from "./agency-selection";

describe("resolvePostLoginRoute", () => {
  it("envoie vers le tableau de bord par défaut", () => {
    expect(resolvePostLoginRoute({})).toBe("/");
  });

  it("priorise la configuration de l'entreprise", () => {
    expect(
      resolvePostLoginRoute({
        needsCompanySetup: true,
        requiresAgencySelection: true,
      }),
    ).toBe(COMPANY_SETUP_PATH);
  });

  it("envoie vers le choix d'établissement", () => {
    expect(resolvePostLoginRoute({ requiresAgencySelection: true })).toBe(
      AGENCY_SELECTION_PATH,
    );
  });
});

describe("isAgencyPending", () => {
  it("détecte un jeton en attente de choix", () => {
    expect(isAgencyPending({ requires_agency_selection: true })).toBe(true);
  });

  it("ne signale rien sans jeton", () => {
    expect(isAgencyPending(null)).toBe(false);
    expect(isAgencyPending(undefined)).toBe(false);
  });

  it("accepte un jeton déjà porteur d'un établissement", () => {
    expect(
      isAgencyPending({ requires_agency_selection: false, agency_id: 3 }),
    ).toBe(false);
  });
});

describe("shouldLeaveAgencySelection", () => {
  it("redirige un utilisateur déjà positionné", () => {
    expect(
      shouldLeaveAgencySelection({ requires_agency_selection: false, agency_id: 2 }),
    ).toBe(true);
  });

  it("maintient l'écran tant que le choix est en attente", () => {
    expect(
      shouldLeaveAgencySelection({ requires_agency_selection: true, agency_id: null }),
    ).toBe(false);
  });

  it("ne redirige pas sans profil chargé", () => {
    expect(shouldLeaveAgencySelection(null)).toBe(false);
  });
});
