/** Pastille d'état du module Paie : libellé français et couleur par état. */
import { stateDisplay, type StateMap } from "@/lib/payroll";
import { cn, TONE_CLASSES } from "@/lib/utils";

export function StatePill({ states, state }: { states: StateMap; state: string }) {
  const { label, tone } = stateDisplay(states, state);
  return (
    <span
      className={cn(
        "inline-flex items-center whitespace-nowrap rounded-chip px-2.5 py-0.5 text-tiny font-medium",
        TONE_CLASSES[tone],
      )}
    >
      {label}
    </span>
  );
}
