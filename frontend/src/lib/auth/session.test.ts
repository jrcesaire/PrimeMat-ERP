import { dropClosedSession, rememberSession } from "./session";

const storage = new Map<string, string>();
let cookies: string[] = [];
let cookiesAllowed = true;

beforeEach(() => {
  storage.clear();
  storage.set("accessToken", "a").set("refreshToken", "r");
  cookies = [];
  cookiesAllowed = true;
  Object.assign(globalThis, {
    localStorage: {
      getItem: (key: string) => storage.get(key) ?? null,
      setItem: (key: string, value: string) => void storage.set(key, value),
      removeItem: (key: string) => void storage.delete(key),
    },
    document: {
      get cookie() {
        return cookies.join("; ");
      },
      set cookie(value: string) {
        if (cookiesAllowed) cookies.push(value.split(";")[0]);
      },
    },
  });
});

const closeBrowser = () => {
  cookies = [];
};

it("conserve la session après fermeture quand « Rester connecté » est coché", () => {
  rememberSession(true);
  closeBrowser();
  dropClosedSession();
  expect(storage.get("accessToken")).toBe("a");
});

it("garde la session ouverte d'un onglet à l'autre", () => {
  rememberSession(false);
  dropClosedSession();
  expect(storage.get("accessToken")).toBe("a");
});

it("oublie les jetons après fermeture du navigateur", () => {
  rememberSession(false);
  closeBrowser();
  dropClosedSession();
  expect(storage.size).toBe(0);
});

it("ne touche pas aux sessions ouvertes avant cette option", () => {
  dropClosedSession();
  expect(storage.get("refreshToken")).toBe("r");
});

it("ne déconnecte pas quand le navigateur refuse les cookies", () => {
  cookiesAllowed = false;
  rememberSession(false);
  dropClosedSession();
  expect(storage.get("accessToken")).toBe("a");
});

it("une connexion conservée annule le choix précédent", () => {
  rememberSession(false);
  rememberSession(true);
  closeBrowser();
  dropClosedSession();
  expect(storage.get("accessToken")).toBe("a");
});
