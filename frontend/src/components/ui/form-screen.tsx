/**
 * Formulaires en écran normal — tout le parcours de vente, sans fenêtre.
 *
 * - `FormPage` : la mise en page d'un écran de saisie (retour, titre, contenu,
 *   boutons toujours visibles en bas) ;
 * - `FormScreen` : le même écran, ouvert depuis une page. Il prend sa place dans
 *   la zone de contenu ; la page reste montée mais masquée, si bien qu'une
 *   saisie en cours, une recherche ou un défilement se retrouvent au retour.
 *   Le bouton « précédent » du navigateur referme l'écran.
 *
 * `FormScreen` accepte les mêmes propriétés que `FormDialog`. Là où aucun écran
 * ne peut s'ouvrir (caisse en plein écran, intérieur d'une fenêtre), il en
 * devient une.
 */
"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { usePathname } from "next/navigation";
import { createPortal } from "react-dom";
import { ArrowLeft } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { InDialogContext } from "@/components/ui/dialog";
import { FormDialog, type FormDialogProps } from "@/components/ui/form-dialog";
import { Notice } from "@/components/ui/notice";
import { useFormSubmit } from "@/hooks/useFormSubmit";
import { cn, lastRouteSegment } from "@/lib/utils";

const WIDTHS = {
  sm: "max-w-2xl",
  md: "max-w-3xl",
  lg: "max-w-5xl",
  /** Document complet : toute la largeur, sans carte autour du contenu. */
  full: "",
} as const;

type FormPageProps = Omit<FormDialogProps, "open" | "onOpenChange"> & {
  /** Retour, « Annuler ». */
  onClose: () => void;
};

export function FormPage({
  onClose,
  title,
  description,
  size = "md",
  error,
  onSubmit,
  submitLabel = "Enregistrer",
  pending = false,
  submitDisabled = false,
  submitOnEnter = true,
  children,
}: FormPageProps) {
  const { bodyRef, submit, handleKeyDown } = useFormSubmit({
    onSubmit,
    pending,
    submitDisabled,
    submitOnEnter,
  });
  const full = size === "full";

  return (
    <div
      className={cn(
        "mx-auto flex w-full flex-col gap-5",
        WIDTHS[size],
        // Un document court garde sa barre du bas en bas de l'écran.
        // Marges latérales : 60 px avec celles de la zone de contenu.
        full && "min-h-[calc(100dvh-var(--frame-height,8rem))] lg:px-10",
      )}
    >
      <div className="flex items-start gap-3">
        <Button
          type="button"
          variant="outline"
          size="icon"
          className="shrink-0"
          disabled={pending}
          onClick={onClose}
          title="Revenir"
          aria-label="Revenir"
        >
          <ArrowLeft className="h-4 w-4" />
        </Button>
        <div className="min-w-0">
          <h1
            tabIndex={-1}
            data-screen-title
            className="break-words text-page font-semibold leading-tight text-ink outline-none"
          >
            {title}
          </h1>
          {description && <p className="mt-1 text-body text-muted">{description}</p>}
        </div>
      </div>

      <div
        ref={bodyRef}
        onKeyDown={handleKeyDown}
        className={full ? "flex flex-1 flex-col gap-4" : undefined}
      >
        {full ? children : <Card className="space-y-4 p-5 sm:p-6">{children}</Card>}
      </div>

      {(onSubmit || error) && (
        // -bottom-6 : compense le rembourrage de la zone de contenu.
        <div className="sticky -bottom-6 z-20 -mb-6 space-y-3 border-t border-line bg-canvas py-4">
          {error && <Notice tone="danger">{error}</Notice>}
          {onSubmit && (
            <div className="flex justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                className="flex-1 sm:flex-none"
                disabled={pending}
                onClick={onClose}
              >
                Annuler
              </Button>
              <Button
                type="button"
                className="flex-1 sm:flex-none"
                loading={pending}
                disabled={submitDisabled}
                onClick={submit}
              >
                {submitLabel}
              </Button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// --- Écran ouvert à la place d'une page --------------------------------------

interface ScreenStack {
  /** Emplacement des écrans dans la zone de contenu. */
  host: HTMLElement | null;
  /** Écran visible : le dernier ouvert. */
  top: string | null;
  open: (id: string) => () => void;
}

const ScreenContext = createContext<ScreenStack | null>(null);

/** Entrée d'historique posée par un écran ouvert. */
const HISTORY_KEY = "formScreen";

/** Vrai quand « précédent » refermera un écran au lieu de quitter la page. */
export function backClosesScreen(): boolean {
  return Boolean(window.history.state?.[HISTORY_KEY]);
}

/** Zone de contenu du tableau de bord : la page, ou l'écran ouvert à sa place. */
export function FormScreenProvider({
  enabled = true,
  children,
}: {
  /** Faux en caisse plein écran : les formulaires y restent des fenêtres. */
  enabled?: boolean;
  children: React.ReactNode;
}) {
  const [host, setHost] = useState<HTMLElement | null>(null);
  const [stack, setStack] = useState<string[]>([]);
  // Où revenir une fois le dernier écran refermé.
  const origin = useRef<{ scroll: number; focus: HTMLElement | null } | null>(null);
  const top = stack.at(-1) ?? null;

  // `/xxx/new` ouvre son formulaire dès l'arrivée : la liste ne doit pas
  // apparaître un instant avant lui.
  const onNewRoute = lastRouteSegment(usePathname()) === "new";
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);

  const open = useCallback(
    (id: string) => {
      const active = document.activeElement as HTMLElement | null;
      origin.current ??= {
        scroll: host?.closest("main")?.scrollTop ?? 0,
        focus: active && !host?.contains(active) ? active : null,
      };
      setStack((ids) => [...ids, id]);
      return () => setStack((ids) => ids.filter((other) => other !== id));
    },
    [host],
  );

  useLayoutEffect(() => {
    const main = host?.closest("main");
    if (!main) return;
    if (top) {
      main.scrollTop = 0;
      if (!host?.contains(document.activeElement)) {
        const titles = host?.querySelectorAll<HTMLElement>("[data-screen-title]");
        titles?.[titles.length - 1]?.focus({ preventScroll: true });
      }
    } else if (origin.current) {
      const { scroll, focus } = origin.current;
      origin.current = null;
      main.scrollTop = scroll;
      if (focus?.isConnected) focus.focus({ preventScroll: true });
    }
  }, [top, host]);

  const value = useMemo(() => ({ host, top, open }), [host, top, open]);
  return (
    <ScreenContext.Provider value={enabled ? value : null}>
      <div className={cn(!enabled && "h-full", top && "hidden", onNewRoute && !ready && "invisible")}>
        {children}
      </div>
      <div ref={setHost} />
    </ScreenContext.Provider>
  );
}

export interface FormScreenProps extends FormDialogProps {
  /**
   * L'écran a sa propre adresse (`/xxx/new`, `?id=`) : l'historique la connaît
   * déjà et `onOpenChange` y ramène.
   */
  routed?: boolean;
}

export function FormScreen({ routed = false, ...props }: FormScreenProps) {
  const stack = useContext(ScreenContext);
  const inDialog = useContext(InDialogContext);
  if (!stack || inDialog) return <FormDialog {...props} />;
  // `host` n'existe qu'après le premier affichage de la zone de contenu.
  if (!props.open || !stack.host) return null;
  return <OpenScreen {...props} routed={routed} stack={stack} host={stack.host} />;
}

function OpenScreen({
  stack,
  host,
  routed,
  open: _open,
  onOpenChange,
  ...page
}: FormScreenProps & { stack: ScreenStack; host: HTMLElement }) {
  const id = useId();
  const { open } = stack;
  useLayoutEffect(() => open(id), [open, id]);

  // Relu au moment de l'événement, sans reposer l'entrée d'historique.
  const latest = useRef({ onOpenChange, pending: page.pending });
  latest.current = { onOpenChange, pending: page.pending };

  // Retrait différé de l'entrée d'historique : annulé si l'écran se remonte
  // aussitôt (mode strict de React en développement), sinon il se refermerait.
  const closing = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => {
    if (routed) return;
    clearTimeout(closing.current);
    const state = () => window.history.state?.[HISTORY_KEY];
    const push = () =>
      window.history.pushState(
        { ...window.history.state, [HISTORY_KEY]: id },
        "",
        window.location.href,
      );
    if (state() !== id) push();

    const onPopState = () => {
      if (state() === id) return;
      if (latest.current.pending) push();
      else latest.current.onOpenChange(false);
    };
    window.addEventListener("popstate", onPopState);
    return () => {
      window.removeEventListener("popstate", onPopState);
      // Refermé par un bouton : son entrée d'historique est retirée. Après une
      // navigation, l'entrée courante n'est plus la sienne et rien ne bouge.
      closing.current = setTimeout(() => state() === id && window.history.back(), 0);
    };
  }, [routed, id]);

  return createPortal(
    <div className={cn(stack.top !== id && "hidden")}>
      <FormPage {...page} onClose={() => onOpenChange(false)} />
    </div>,
    host,
  );
}
