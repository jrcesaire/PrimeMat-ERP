/**
 * Client HTTP de la console.
 *
 * Même mécanique que l'ERP (`frontend/src/lib/api/client.ts`) — ajout du jeton,
 * rafraîchissement transparent, file d'attente des requêtes concurrentes — avec
 * trois différences assumées :
 *
 * 1. les jetons sont ceux de la console (`admin.*`, cf. `lib/auth/auth.ts`) ;
 * 2. l'écran de repli est `/login` de la console, jamais celui de l'ERP ;
 * 3. une réponse `403 admin_console_forbidden` vide la session : ce n'est pas
 *    une erreur d'écran, c'est un retrait de droit.
 */
import axios, { AxiosError, InternalAxiosRequestConfig } from "axios";

import {
  clearTokens,
  getAccessToken,
  getRefreshToken,
  setTokens,
} from "@/lib/auth/auth";

export const LOGIN_PATH = "/login";

export const apiClient = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1",
  timeout: 30000,
});

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = getAccessToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

let isRefreshing = false;
let failedQueue: Array<{ resolve: (value: unknown) => void; reject: (error: unknown) => void }> =
  [];

function processQueue(error: unknown) {
  failedQueue.forEach((prom) => (error ? prom.reject(error) : prom.resolve(null)));
  failedQueue = [];
}

function toLogin(): void {
  clearTokens();
  if (typeof window !== "undefined" && !window.location.pathname.startsWith(LOGIN_PATH)) {
    window.location.href = LOGIN_PATH;
  }
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as InternalAxiosRequestConfig & { _retry?: boolean };
    const status = error.response?.status;

    // ---- Rafraîchissement sur 401 (une seule fois par requête) ---------- //
    const isCredentialRoute = ["/core/auth/login", "/core/auth/refresh"].some(
      (route) => original?.url?.includes(route),
    );
    if (status === 401 && original && !original._retry && !isCredentialRoute) {
      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          failedQueue.push({ resolve, reject });
        }).then(() => apiClient(original));
      }

      original._retry = true;
      isRefreshing = true;

      try {
        const refreshToken = getRefreshToken();
        if (!refreshToken) throw new Error("no_refresh_token");

        // `axios` nu : via `apiClient`, un refus se mettait en attente de
        // lui-même et l'écran restait figé.
        const res = await axios.post(
          "/core/auth/refresh",
          { refresh_token: refreshToken },
          { baseURL: apiClient.defaults.baseURL, timeout: 15000 },
        );
        setTokens(res.data);
        processQueue(null);
        original.headers.Authorization = `Bearer ${res.data.access_token}`;
        return apiClient(original);
      } catch (refreshError) {
        processQueue(refreshError);
        toLogin();
        return Promise.reject(refreshError);
      } finally {
        isRefreshing = false;
      }
    }

    // ---- Retrait du droit d'entrée : la session n'a plus de sens -------- //
    if (status === 403) {
      const detail = (error.response?.data as { detail?: unknown } | undefined)?.detail;
      if (
        detail !== null &&
        typeof detail === "object" &&
        (detail as { code?: string }).code === "admin_console_forbidden"
      ) {
        toLogin();
      }
    }

    return Promise.reject(error);
  },
);

export interface ApiError {
  message: string;
  status?: number;
  code?: string;
}

/** Extrait un message affichable d'une erreur Axios (y compris `detail.code`). */
export function handleApiError(error: unknown): ApiError {
  if (error instanceof AxiosError) {
    const data = error.response?.data as
      | { detail?: unknown }
      | undefined;
    const detail = data?.detail;

    if (typeof detail === "string") {
      return { message: detail, status: error.response?.status };
    }
    if (detail && typeof detail === "object") {
      const shaped = detail as { code?: string; message?: string };
      return {
        message: shaped.message || error.message,
        status: error.response?.status,
        code: shaped.code,
      };
    }
    return { message: error.message, status: error.response?.status };
  }
  if (error instanceof Error) return { message: error.message };
  return { message: "Erreur inconnue" };
}
