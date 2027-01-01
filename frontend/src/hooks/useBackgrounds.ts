/**
 * Images d'arrière-plan de l'entreprise, et image choisie sur cet appareil.
 */
"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";
import {
  backgroundVeils,
  getBackgroundChoice,
  setBackgroundChoice,
  subscribeBackgroundChoice,
  type DisplayBackground,
} from "@/lib/background";

const BACKGROUNDS_KEY = ["display-backgrounds"];
const URL_PATH = "/core/settings/backgrounds";

export function useBackgrounds(enabled = true) {
  return useQuery({
    queryKey: BACKGROUNDS_KEY,
    enabled,
    queryFn: async (): Promise<DisplayBackground[]> => (await apiClient.get(URL_PATH)).data,
    staleTime: 5 * 60_000,
  });
}

export function useBackgroundChoice(): string | null {
  return useSyncExternalStore(subscribeBackgroundChoice, getBackgroundChoice, () => null);
}

export function useBackgroundActions() {
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: BACKGROUNDS_KEY });

  const add = useMutation({
    mutationFn: async (file: File): Promise<DisplayBackground> => {
      const form = new FormData();
      form.append("file", file);
      const res = await apiClient.post(URL_PATH, form, {
        headers: { "Content-Type": "multipart/form-data" },
        // Une photo de plusieurs Mo peut être longue à envoyer.
        timeout: 120_000,
      });
      return res.data;
    },
    onSettled: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: string) => apiClient.delete(`${URL_PATH}/${id}`),
    onSuccess: (_result, id) => {
      if (getBackgroundChoice() === id) setBackgroundChoice(null);
    },
    onSettled: refresh,
  });
  return { add, remove };
}

/**
 * Adresses locales des images déjà reçues. L'API exige le jeton de session, que
 * `url(...)` ne sait pas envoyer : l'image est donc téléchargée, une seule fois.
 */
const received = new Map<string, Promise<string>>();

function loadImage(id: string, variant: "full" | "blur" | "thumb"): Promise<string> {
  const key = `${id}/${variant}`;
  let url = received.get(key);
  if (!url) {
    url = apiClient
      .get(`${URL_PATH}/${key}`, { responseType: "blob" })
      .then((res) => URL.createObjectURL(res.data));
    url.catch(() => received.delete(key));
    received.set(key, url);
  }
  return url;
}

export function useBackgroundThumb(id: string): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    loadImage(id, "thumb").then(
      (next) => active && setUrl(next),
      () => undefined,
    );
    return () => {
      active = false;
    };
  }, [id]);
  return url;
}

const VARIABLES = [
  "--page-image",
  "--card-image",
  "--veil-light",
  "--tint-light",
  "--veil-dark",
  "--tint-dark",
];

/** Pose l'image choisie derrière l'écran ; sans elle, le dégradé d'origine. */
export function useApplyBackground() {
  const choice = useBackgroundChoice();
  const { data: backgrounds } = useBackgrounds(choice !== null);
  const background = backgrounds?.find((item) => item.id === choice);
  const { id, dark, light } = background ?? {};

  useEffect(() => {
    const { style } = document.documentElement;
    const clear = () => VARIABLES.forEach((name) => style.removeProperty(name));
    if (!id || dark === undefined || light === undefined) {
      clear();
      return;
    }
    let active = true;
    Promise.all([loadImage(id, "full"), loadImage(id, "blur")]).then(
      ([full, blur]) => {
        if (!active) return;
        style.setProperty("--page-image", `url("${full}")`);
        style.setProperty("--card-image", `url("${blur}")`);
        for (const [name, value] of Object.entries(backgroundVeils({ dark, light }))) {
          style.setProperty(name, value);
        }
      },
      () => active && clear(),
    );
    return () => {
      active = false;
    };
  }, [id, dark, light]);
}
