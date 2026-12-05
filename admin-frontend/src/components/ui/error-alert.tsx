/**
 * Message d'erreur en ligne.
 *
 * `role="alert"` : une erreur de chargement ou de validation doit être annoncée,
 * pas seulement affichée. Le message porte toujours une action de reprise
 * (« Réessayer ») — jamais une constatation seule.
 */
import { cn } from "@/lib/utils";
import { AlertTriangle, RotateCw } from "lucide-react";

import { Button } from "./button";

export function ErrorAlert({
  message,
  onRetry,
  className,
}: {
  message: string;
  onRetry?: () => void;
  className?: string;
}) {
  return (
    <div
      role="alert"
      className={cn(
        "flex flex-wrap items-center justify-between gap-3 rounded-card border border-line bg-danger-soft px-4 py-3",
        className,
      )}
    >
      <p className="flex items-center gap-2 text-body text-danger">
        <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
        {message}
      </p>
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry}>
          <RotateCw className="h-4 w-4" aria-hidden="true" />
          Réessayer
        </Button>
      )}
    </div>
  );
}
