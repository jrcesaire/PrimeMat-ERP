/**
 * Choix d'une période de paie dans un calendrier de mois.
 *
 * Les douze mois sont toujours visibles, même sans aucune période : ceux qui en
 * ont une portent un point. Si un mois compte plusieurs périodes, elles sont
 * proposées sous la grille.
 */
"use client";

import { useEffect, useRef, useState } from "react";
import { CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import { monthLabel, periodsOfMonth } from "@/lib/payroll";
import type { PayrollPeriod } from "@/lib/types";
import { cn } from "@/lib/utils";

export interface CalendarMonth {
  year: number;
  /** 0 = janvier. */
  month: number;
}

const MONTHS = Array.from({ length: 12 }, (_, month) => ({
  month,
  short: new Date(2000, month, 1).toLocaleDateString("fr-FR", { month: "short" }),
}));

export function PeriodCalendar({
  periods,
  value,
  periodId,
  onSelect,
  labelledBy,
}: {
  periods: PayrollPeriod[];
  value: CalendarMonth | null;
  periodId: number | null;
  /** `period` est absent quand le mois choisi n'a pas encore de période. */
  onSelect: (month: CalendarMonth, period?: PayrollPeriod) => void;
  labelledBy: string;
}) {
  const boxRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [year, setYear] = useState(() => new Date().getFullYear());

  useEffect(() => {
    if (!open) return;
    const outside = (event: MouseEvent) => {
      if (!boxRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", outside);
    return () => document.removeEventListener("mousedown", outside);
  }, [open]);

  const toggle = () => {
    if (!open) {
      setYear(value?.year ?? new Date().getFullYear());
    }
    setOpen(!open);
  };

  const close = () => {
    setOpen(false);
    buttonRef.current?.focus();
  };

  const pick = (month: number) => {
    const found = periodsOfMonth(periods, year, month);
    onSelect({ year, month }, found[0]);
    // Plusieurs périodes : le calendrier reste ouvert pour choisir la bonne.
    if (found.length < 2) close();
  };

  const selected = periods.find((period) => period.id === periodId);
  const siblings =
    value && value.year === year ? periodsOfMonth(periods, year, value.month) : [];

  return (
    <div
      ref={boxRef}
      className="relative"
      onKeyDown={(event) => {
        if (event.key === "Escape" && open) close();
      }}
    >
      <button
        ref={buttonRef}
        type="button"
        id={`${labelledBy}-button`}
        aria-labelledby={`${labelledBy} ${labelledBy}-button`}
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={toggle}
        className="flex h-10 w-full items-center justify-between gap-2 rounded-control border border-line bg-surface px-3 text-left text-body text-ink focus:border-primary focus:outline-none focus:ring-2 focus:ring-[var(--btn-ring)]"
      >
        <span className={cn("truncate", !value && "text-muted")}>
          {selected?.name ?? (value ? monthLabel(value.year, value.month) : "Choisir un mois")}
        </span>
        <CalendarDays className="h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Calendrier des périodes de paie"
          className="absolute left-0 top-full z-40 mt-1 w-full min-w-[17rem] rounded-card border border-line bg-surface p-3 shadow-xl"
        >
          <div className="mb-2 flex items-center justify-between">
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label="Année précédente"
              onClick={() => setYear(year - 1)}
            >
              <ChevronLeft className="h-4 w-4" />
            </Button>
            <span aria-live="polite" className="text-body font-semibold tabular-nums text-ink">
              {year}
            </span>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label="Année suivante"
              onClick={() => setYear(year + 1)}
            >
              <ChevronRight className="h-4 w-4" />
            </Button>
          </div>

          <div className="grid grid-cols-3 gap-1">
            {MONTHS.map(({ month, short }) => {
              const count = periodsOfMonth(periods, year, month).length;
              const active = value?.year === year && value.month === month;
              return (
                <button
                  key={month}
                  type="button"
                  aria-pressed={active}
                  aria-label={`${monthLabel(year, month)}${
                    count ? `, ${count} période${count > 1 ? "s" : ""}` : ", sans période"
                  }`}
                  onClick={() => pick(month)}
                  className={cn(
                    "flex h-12 flex-col items-center justify-center rounded-control text-body transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]",
                    active
                      ? "bg-primary-soft font-semibold text-primary"
                      : count
                        ? "font-medium text-ink hover:bg-subtle"
                        : "text-muted hover:bg-subtle",
                  )}
                >
                  {short}
                  <span
                    aria-hidden="true"
                    className={cn("mt-1 h-1.5 w-1.5 rounded-full", count && "bg-primary")}
                  />
                </button>
              );
            })}
          </div>

          {siblings.length > 1 && value && (
            <ul className="mt-2 space-y-1 border-t border-line pt-2">
              {siblings.map((period) => (
                <li key={period.id}>
                  <button
                    type="button"
                    aria-pressed={period.id === periodId}
                    onClick={() => {
                      onSelect(value, period);
                      close();
                    }}
                    className={cn(
                      "w-full rounded-control px-3 py-2 text-left text-body hover:bg-subtle",
                      period.id === periodId ? "font-semibold text-primary" : "text-ink",
                    )}
                  >
                    {period.name}
                  </button>
                </li>
              ))}
            </ul>
          )}

          <p className="mt-2 flex items-center gap-2 text-small text-muted">
            <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-primary" />
            Période de paie créée
          </p>
        </div>
      )}
    </div>
  );
}
