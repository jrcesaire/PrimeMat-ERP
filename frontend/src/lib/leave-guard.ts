/**
 * Saisie non enregistrée : demande confirmation avant de quitter la page.
 *
 * Un écran de saisie n'isole pas du reste de l'application : l'en-tête, la
 * recherche et le menu restent à portée de clic. L'écran déclare sa question
 * (`useLeaveGuard`) ; les navigations par code la posent (`canLeave`), les liens
 * sont interceptés et le navigateur avertit en cas de fermeture de l'onglet.
 */
"use client";

import { useCallback, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";

type Question = () => Promise<boolean>;

let current: Question | null = null;

/** Vrai si rien n'est en attente, ou si l'utilisateur accepte de quitter. */
export async function canLeave(): Promise<boolean> {
  return current ? current() : true;
}

/** Ouvre une page, après accord si une saisie n'est pas enregistrée. */
export function useGuardedPush(): (href: string) => void {
  const router = useRouter();
  return useCallback(
    (href) => void canLeave().then((leave) => leave && router.push(href)),
    [router],
  );
}

/** Adresse interne visée par un clic simple sur un lien, sinon `null`. */
export function internalLinkTarget(event: MouseEvent): string | null {
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
    return null;
  }
  const link = (event.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
  if (!link || link.hasAttribute("download") || (link.target && link.target !== "_self")) {
    return null;
  }
  const url = new URL(link.href, window.location.href);
  if (url.origin !== window.location.origin) return null;
  const here = window.location;
  if (url.pathname === here.pathname && url.search === here.search) return null;
  return url.pathname + url.search + url.hash;
}

export function useLeaveGuard(active: boolean, question: Question) {
  const router = useRouter();
  const latest = useRef(question);
  latest.current = question;

  useEffect(() => {
    if (!active) return;
    const ask: Question = () => latest.current();
    current = ask;

    const onClick = (event: MouseEvent) => {
      const href = internalLinkTarget(event);
      if (!href) return;
      event.preventDefault();
      event.stopPropagation();
      void ask().then((leave) => leave && router.push(href));
    };
    const onUnload = (event: BeforeUnloadEvent) => event.preventDefault();

    document.addEventListener("click", onClick, true);
    window.addEventListener("beforeunload", onUnload);
    return () => {
      if (current === ask) current = null;
      document.removeEventListener("click", onClick, true);
      window.removeEventListener("beforeunload", onUnload);
    };
  }, [active, router]);
}
