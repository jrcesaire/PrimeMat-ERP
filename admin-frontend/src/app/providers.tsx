/**
 * Providers de la console : cache de requêtes et thème.
 *
 * Pas de `ConfirmProvider` ni de chargeur de téléchargement ici : la console
 * n'a ni suppression en masse ni export de documents. On ajoute le strict
 * nécessaire, chaque dépendance en plus étant une surface en plus.
 */
"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ThemeProvider } from "next-themes";
import { useState } from "react";

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 1000 * 60,
            // Une seule nouvelle tentative : une console qui martèle l'API en
            // cas de panne est plus gênante qu'utile.
            retry: 1,
          },
        },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider
        attribute="class"
        defaultTheme="light"
        enableSystem={false}
        storageKey="admin-color-mode"
      >
        {children}
      </ThemeProvider>
    </QueryClientProvider>
  );
}
