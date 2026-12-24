/**
 * Expiration de session : aucune requête ne doit rester en attente.
 *
 * Avant correction, un jeton de rafraîchissement refusé (ou absent) laissait
 * l'écran figé : la requête de rafraîchissement s'attendait elle-même.
 */
import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";

import { apiClient } from "./client";

const storage = new Map<string, string>();
const assign = jest.fn();

function respond(config: InternalAxiosRequestConfig, status: number, data: unknown) {
  const response = { config, status, data, statusText: "", headers: {} };
  if (status < 400) return Promise.resolve(response);
  return Promise.reject(
    new AxiosError("refus", undefined, config, null, response as never),
  );
}

/** Serveur factice : refuse tout jeton autre que « neuf ». */
function serve(refreshStatus: number) {
  const calls = { refresh: 0 };
  const adapter = (config: InternalAxiosRequestConfig) => {
    if (config.url?.includes("/core/auth/refresh")) {
      calls.refresh += 1;
      return respond(config, refreshStatus, {
        access_token: "neuf",
        refresh_token: "r2",
        detail: "Jeton expiré",
      });
    }
    const ok = config.headers.Authorization === "Bearer neuf";
    return respond(config, ok ? 200 : 401, { ok, detail: "Non authentifié" });
  };
  apiClient.defaults.adapter = adapter as never;
  axios.defaults.adapter = adapter as never;
  return calls;
}

beforeEach(() => {
  storage.clear();
  assign.mockClear();
  const localStorage = {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => void storage.set(key, value),
    removeItem: (key: string) => void storage.delete(key),
  };
  Object.assign(globalThis, {
    localStorage,
    window: { localStorage, location: { pathname: "/dashboard", assign } },
  });
});

it("rafraîchit une seule fois et rejoue toutes les requêtes", async () => {
  storage.set("accessToken", "vieux").set("refreshToken", "r1");
  const calls = serve(200);
  const results = await Promise.all([1, 2, 3].map((n) => apiClient.get(`/x/${n}`)));
  expect(results.every((r) => r.status === 200)).toBe(true);
  expect(calls.refresh).toBe(1);
  expect(storage.get("accessToken")).toBe("neuf");
  expect(assign).not.toHaveBeenCalled();
});

it("ramène à la connexion quand le rafraîchissement est refusé", async () => {
  storage.set("accessToken", "vieux").set("refreshToken", "r1");
  serve(401);
  const results = await Promise.allSettled([1, 2].map((n) => apiClient.get(`/x/${n}`)));
  expect(results.every((r) => r.status === "rejected")).toBe(true);
  expect(storage.size).toBe(0);
  expect(assign).toHaveBeenCalledWith("/login");
});

it("ramène à la connexion sans jeton de rafraîchissement", async () => {
  storage.set("accessToken", "vieux");
  serve(200);
  await expect(apiClient.get("/x")).rejects.toBeDefined();
  expect(assign).toHaveBeenCalledWith("/login");
});

it("laisse l'écran de connexion afficher un mot de passe refusé", async () => {
  const calls = serve(200);
  await expect(apiClient.post("/core/auth/login", {})).rejects.toBeDefined();
  expect(calls.refresh).toBe(0);
  expect(assign).not.toHaveBeenCalled();
});
