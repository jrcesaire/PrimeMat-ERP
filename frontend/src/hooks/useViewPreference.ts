/**
 * Préférence d'affichage persistée (lot L1-bis).
 *
 * Le premier rendu utilise toujours `fallback` ; la valeur mémorisée n'est
 * appliquée qu'après le montage. C'est volontaire : lire `localStorage` pendant
 * le rendu provoquerait une divergence d'hydratation entre serveur et client.
 */
"use client";

import { useCallback, useEffect, useState } from "react";

import {
  DEFAULT_VIEW,
  readStoredView,
  writeStoredView,
  type ViewMode,
} from "@/lib/view-preference";

export function useViewPreference(
  resource: string,
  fallback: ViewMode = DEFAULT_VIEW,
): readonly [ViewMode, (view: ViewMode) => void] {
  const [view, setView] = useState<ViewMode>(fallback);

  useEffect(() => {
    setView(readStoredView(resource, fallback));
  }, [resource, fallback]);

  const update = useCallback(
    (next: ViewMode) => {
      setView(next);
      writeStoredView(resource, next);
    },
    [resource],
  );

  return [view, update] as const;
}
