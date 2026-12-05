/**
 * Prévisualisation « ce que ce rôle ouvre ».
 *
 * Deux colonnes : les écrans accordés, puis ceux qui restent fermés. C'est la
 * question qu'un administrateur se pose réellement avant d'enregistrer — « si
 * j'attribue ce rôle, que verra la personne ? ».
 *
 * La prévisualisation **n'accorde rien** : le serveur reste seul juge.
 */
"use client";

import { Check, Minus } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { splitScreens } from "@/lib/permissions";

const MODULE_LABELS: Record<string, string> = {
  workspace: "Espace de travail",
  commercial: "Gestion commerciale",
  finance: "Finances",
  administration: "Administration",
};

export function RolePreview({ codes }: { codes: ReadonlySet<string> }) {
  const { opened, closed } = splitScreens(codes);

  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <div>
        <p className="mb-2 flex items-center gap-2 text-body font-medium text-ink">
          <Check className="h-4 w-4 text-primary" aria-hidden="true" />
          Écrans ouverts
          <Badge variant="success">{opened.length}</Badge>
        </p>
        {opened.length === 0 ? (
          <p className="text-small text-muted">Aucun écran.</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {opened.map((screen) => (
              <li
                key={screen.key}
                className="flex items-baseline justify-between gap-2 rounded-control border border-line px-3 py-1.5"
              >
                <span className="text-body text-ink">{screen.label}</span>
                <span className="text-micro text-faint">
                  {MODULE_LABELS[screen.module] ?? screen.module}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div>
        <p className="mb-2 flex items-center gap-2 text-body font-medium text-ink">
          <Minus className="h-4 w-4 text-faint" aria-hidden="true" />
          Écrans fermés
          <Badge variant="secondary">{closed.length}</Badge>
        </p>
        {closed.length === 0 ? (
          <p className="text-small text-muted">
            Ce rôle ouvre tous les écrans : vérifiez que c&apos;est voulu.
          </p>
        ) : (
          <ul className="flex flex-col gap-1">
            {closed.map((screen) => (
              <li
                key={screen.key}
                className="rounded-control border border-line px-3 py-1.5 text-body text-faint"
              >
                {screen.label}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
