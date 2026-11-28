/**
 * Providers — regroupe QueryClient et ThemeProvider côté client.
 */
"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { ThemeProvider as NextThemesProvider } from "next-themes";
import { ConfirmProvider } from "@/components/ui/confirm";
import { DownloadLoader } from "@/components/shared/download-loader";
import { ThemeProvider } from "@/components/providers/theme-provider";

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 1000 * 60 * 5,
            retry: 1,
          },
        },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>
      <NextThemesProvider
        attribute="class"
        defaultTheme="system"
        enableSystem
        storageKey="pm-color-mode"
      >
        <ThemeProvider>
          <ConfirmProvider>{children}</ConfirmProvider>
          <DownloadLoader />
        </ThemeProvider>
      </NextThemesProvider>
    </QueryClientProvider>
  );
}