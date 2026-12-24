/**
 * Menu latéral en tiroir, pour les écrans étroits.
 *
 * Sur un téléphone, la barre latérale fixe occupait la moitié de la largeur.
 * Le tiroir s'appuie sur Radix Dialog : le focus y reste piégé, Échap le
 * referme et le focus revient au bouton d'ouverture.
 */
"use client";

import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { useEffect, useRef } from "react";
import { usePathname } from "next/navigation";

import { Sidebar } from "@/components/layout/sidebar";

export function MobileNav({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const pathname = usePathname();
  // Le tiroir s'ouvre depuis l'en-tête, sans déclencheur Radix : c'est à lui de
  // retenir l'élément à qui rendre le focus.
  const opener = useRef<HTMLElement | null>(null);

  // Une entrée choisie referme le tiroir.
  useEffect(() => {
    onOpenChange(false);
  }, [pathname, onOpenChange]);

  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm lg:hidden" />
        <DialogPrimitive.Content
          aria-describedby={undefined}
          onOpenAutoFocus={() => {
            opener.current = document.activeElement as HTMLElement | null;
          }}
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            opener.current?.focus();
          }}
          className="fixed inset-y-0 left-0 z-50 flex max-w-[85vw] outline-none lg:hidden"
        >
          <DialogPrimitive.Title className="sr-only">
            Menu principal
          </DialogPrimitive.Title>
          <Sidebar />
          <DialogPrimitive.Close
            aria-label="Fermer le menu"
            className="m-2 flex h-10 w-10 shrink-0 items-center justify-center rounded-control bg-surface text-ink"
          >
            <X className="h-5 w-5" />
          </DialogPrimitive.Close>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
