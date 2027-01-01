/**
 * API client — wrapper Axios autour de l'ERP backend.
 *
 * Gère automatiquement :
 * - l'ajout du token JWT (Authorization: Bearer)
 * - le rafraîchissement du token
 * - les réponses d'erreur
 */
import axios, { AxiosError, InternalAxiosRequestConfig } from "axios";
import { dropClosedSession } from "../auth/session";
import { readableDetail } from "./errors";

// Avant toute requête : une session « non conservée » ne survit pas à la
// fermeture du navigateur.
dropClosedSession();

export const apiClient = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1",
  timeout: 30000,
});

/** Code machine renvoyé par le serveur quand le profil est incomplet. */
export const COMPANY_INCOMPLETE = "company_incomplete";

/** Écran vers lequel ramener l'utilisateur dans ce cas. */
export const COMPANY_SETUP_PATH = "/setup/company";

// Intercepteur requête — ajoute le token
apiClient.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = typeof window !== "undefined" ? localStorage.getItem("accessToken") : null;
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error: AxiosError) => Promise.reject(error),
);

// Intercepteur réponse — rafraîchit le token si expiré
let isRefreshing = false;
let failedQueue: Array<{
  resolve: (value: unknown) => void;
  reject: (error: unknown) => void;
}> = [];

const LOGIN_PATH = "/login";

/** Un 401 sur ces routes est une réponse normale, pas une session expirée. */
const CREDENTIAL_ROUTES = ["/core/auth/login", "/core/auth/refresh"];

/**
 * Fin de session : retour à la connexion par un rechargement complet, qui vide
 * aussi les données en mémoire de l'utilisateur précédent.
 */
function endSession(): void {
  localStorage.removeItem("accessToken");
  localStorage.removeItem("refreshToken");
  if (!window.location.pathname.startsWith(LOGIN_PATH)) {
    window.location.assign(LOGIN_PATH);
  }
}

function processQueue(error: unknown) {
  failedQueue.forEach((prom) => {
    if (error) prom.reject(error);
    else prom.resolve(null);
  });
  failedQueue = [];
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as InternalAxiosRequestConfig & {
      _retry?: boolean;
    };

    const isCredentialRoute = CREDENTIAL_ROUTES.some((route) =>
      originalRequest?.url?.includes(route),
    );
    if (
      error.response?.status === 401 &&
      originalRequest &&
      !originalRequest._retry &&
      !isCredentialRoute &&
      typeof window !== "undefined"
    ) {
      // Une requête n'est rejouée qu'une fois, qu'elle ait attendu ou non.
      originalRequest._retry = true;
      if (isRefreshing) {
        // Attend le rafraîchissement en cours
        return new Promise((resolve, reject) => {
          failedQueue.push({ resolve, reject });
        }).then(() => apiClient(originalRequest));
      }

      isRefreshing = true;

      try {
        const refreshToken = localStorage.getItem("refreshToken");
        if (!refreshToken) throw error;
        // `axios` nu, hors intercepteur : passer par `apiClient` mettait le
        // rafraîchissement refusé en attente de lui-même, écran figé.
        const res = await axios.post(
          "/core/auth/refresh",
          { refresh_token: refreshToken },
          { baseURL: apiClient.defaults.baseURL, timeout: 15000 },
        );
        const { access_token, refresh_token: newRefresh } = res.data;
        localStorage.setItem("accessToken", access_token);
        if (newRefresh) localStorage.setItem("refreshToken", newRefresh);
        processQueue(null);
      } catch (refreshError) {
        processQueue(refreshError);
        // Une panne réseau n'est pas une session expirée : on la signale sans
        // déconnecter l'utilisateur.
        const refused =
          refreshError === error ||
          (refreshError instanceof AxiosError &&
            (refreshError.response?.status ?? 500) < 500);
        if (refused) endSession();
        return Promise.reject(refreshError);
      } finally {
        isRefreshing = false;
      }
      return apiClient(originalRequest);
    }

    // 409 « profil incomplet » : le serveur refuse la création d'un document
    // tant que les mentions obligatoires de l'entreprise manquent. On ramène
    // l'utilisateur au formulaire au lieu de le laisser devant un échec
    // inexpliqué — c'est le comportement demandé pour l'étape reportée.
    const failure = error.response?.data as { detail?: unknown } | undefined;
    const detail = failure?.detail;
    if (
      error.response?.status === 409 &&
      detail !== null &&
      typeof detail === "object" &&
      (detail as { code?: string }).code === COMPANY_INCOMPLETE &&
      typeof window !== "undefined" &&
      !window.location.pathname.startsWith(COMPANY_SETUP_PATH)
    ) {
      window.location.href = COMPANY_SETUP_PATH;
    }

    // 403 « mot de passe provisoire » : le serveur refuse tout tant que le
    // compte n'a pas choisi son propre mot de passe. On y amène l'utilisateur
    // depuis n'importe quel écran — un simple bandeau laisserait des pages
    // vides en 403 sans issue visible.
    if (
      error.response?.status === 403 &&
      detail !== null &&
      typeof detail === "object" &&
      (detail as { code?: string }).code === "password_change_required" &&
      typeof window !== "undefined" &&
      !window.location.pathname.startsWith("/change-password")
    ) {
      window.location.href = "/change-password";
    }

    // Les écrans affichent `detail` tel quel : il devient toujours un texte.
    // Le code machine éventuel reste disponible à côté.
    if (failure && detail !== null && typeof detail === "object") {
      const { message, code } = readableDetail(detail);
      Object.assign(failure, { detail: message ?? error.message, code });
    }

    return Promise.reject(error);
  },
);

export type ApiResponse<T = unknown> = {
  data: T;
  status: number;
  statusText: string;
};

export type ApiError = {
  message: string;
  status?: number;
  detail?: string;
};

export function handleApiError(error: unknown): ApiError {
  if (error instanceof AxiosError) {
    return {
      message: error.response?.data?.detail || error.message,
      status: error.response?.status,
      detail: error.response?.data?.detail,
    };
  }
  if (error instanceof Error) {
    return { message: error.message };
  }
  return { message: "Erreur inconnue" };
}
