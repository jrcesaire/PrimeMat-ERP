/**
 * Pastille « Groupe » / « Personnalisé » d'une fiche du socle partagé (D-06).
 *
 * Rendu nul pour une fiche créée sur le site : seules les lignes héritées ou
 * personnalisées méritent d'être signalées.
 */
"use client";

import { Layers, PenLine } from "lucide-react";

import type { SocleAware } from "@/lib/socle";
import { SOCLE_BADGES, socleState } from "@/lib/socle";
import { cn } from "@/lib/utils";

export function SocleBadge({
  row,
  className,
}: {
  row: SocleAware;
  className?: string;
}) {
  const state = socleState(row);
  const spec = state ? SOCLE_BADGES[state] : null;
  if (!state || !spec) return null;
  const Icon = state === "personalized" ? PenLine : Layers;
  return (
    <span
      title={spec.hint}
      className={cn(
        "inline-flex shrink-0 items-center gap-1 rounded-chip px-2 py-0.5 text-micro font-medium",
        spec.tone,
        className,
      )}
    >
      <Icon className="h-3 w-3" />
      {spec.label}
    </span>
  );
}
