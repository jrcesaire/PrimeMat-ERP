/**
 * Fenêtre modale accessible.
 *
 * Quatre exigences, souvent oubliées :
 * - `Échap` ferme, et le clic sur le voile aussi, sauf pour un formulaire de
 *   saisie (`dismissOnOverlay={false}`) où un clic à côté perdrait les données ;
 * - la touche Tab reste dans la fenêtre : l'arrière-plan est flouté, y envoyer
 *   le focus le rendrait invisible ;
 * - le focus entre dans la fenêtre à l'ouverture, puis revient à l'élément qui
 *   l'avait ouvert (sinon la navigation clavier repart du début de la page) ;
 * - le défilement de la page est gelé pendant l'affichage.
 */
"use client";

import { useEffect, useRef } from "react";
import { X } from "lucide-react";

import { cn } from "@/lib/utils";

const SIZES = {
  sm: "max-w-[480px]",
  lg: "max-w-[800px]",
  xl: "max-w-[1120px]",
} as const;

const FOCUSABLE =
  'a[href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), button:not([disabled]), [tabindex="0"]';

export function Modal({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  tone = "neutral",
  size = "sm",
  dismissOnOverlay = true,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  children?: React.ReactNode;
  footer?: React.ReactNode;
  tone?: "neutral" | "danger";
  size?: keyof typeof SIZES;
  dismissOnOverlay?: boolean;
}) {
  const panelRef = useRef<HTMLDivElement>(null);
  const previouslyFocused = useRef<HTMLElement | null>(null);

  // `onClose` change à chaque rendu chez la plupart des appelants. En faire une
  // dépendance relancerait l'effet, donc rendrait le focus au premier champ à
  // chaque frappe.
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  });

  useEffect(() => {
    if (!open) return;

    previouslyFocused.current = document.activeElement as HTMLElement | null;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        onCloseRef.current();
        return;
      }
      if (event.key !== "Tab" || !panelRef.current) return;
      const items = Array.from(
        panelRef.current.querySelectorAll<HTMLElement>(FOCUSABLE),
      ).filter((item) => item.offsetParent !== null);
      const first = items[0];
      const last = items[items.length - 1];
      if (!first || !last) return;
      const active = document.activeElement;
      const outside = !panelRef.current.contains(active);
      if (event.shiftKey && (outside || active === first)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && (outside || active === last)) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);

    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    // Le premier contrôle interactif prend le focus.
    const focusable = panelRef.current?.querySelector<HTMLElement>(
      "input, select, textarea, button:not([data-modal-close])",
    );
    window.setTimeout(() => (focusable ?? panelRef.current)?.focus(), 0);

    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = overflow;
      previouslyFocused.current?.focus();
    };
  }, [open]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 px-4 py-8 backdrop-blur-sm"
      onMouseDown={(event) => {
        if (dismissOnOverlay && event.target === event.currentTarget) onClose();
      }}
    >
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="modal-title"
        tabIndex={-1}
        className={cn(
          "w-full rounded-card border border-line bg-surface p-5 shadow-pop outline-none",
          "max-h-full overflow-y-auto overscroll-contain",
          SIZES[size],
        )}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h2
              id="modal-title"
              className={cn(
                "font-semibold text-heading",
                tone === "danger" ? "text-danger" : "text-ink",
              )}
            >
              {title}
            </h2>
            {description && (
              <p className="mt-1 text-body text-muted">{description}</p>
            )}
          </div>
          <button
            type="button"
            data-modal-close
            onClick={onClose}
            aria-label="Fermer"
            className="-mr-1 -mt-1 rounded-control p-1 text-muted hover:bg-subtle hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        {children && <div className="mt-4">{children}</div>}
        {footer && <div className="mt-5 flex flex-wrap justify-end gap-2">{footer}</div>}
      </div>
    </div>
  );
}
