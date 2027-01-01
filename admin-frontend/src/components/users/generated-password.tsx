/**
 * Affichage unique d'un mot de passe généré (Q-14).
 *
 * Le mot de passe n'est renvoyé qu'une fois par le serveur : cette fenêtre est
 * donc la seule occasion de le lire. Elle le dit explicitement, propose une
 * copie et ne propose **pas** de le revoir ensuite.
 */
"use client";

import { useState } from "react";
import { Check, Copy, KeyRound } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/modal";

export function GeneratedPasswordDialog({
  open,
  onClose,
  email,
  password,
  title = "Mot de passe généré",
}: {
  open: boolean;
  onClose: () => void;
  email: string;
  password: string | null | undefined;
  title?: string;
}) {
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    if (!password) return;
    try {
      await navigator.clipboard.writeText(password);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Presse-papiers indisponible (contexte non sécurisé) : le mot de passe
      // reste lisible à l'écran, c'est suffisant.
      setCopied(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      description={`Communiquez ce mot de passe à ${email}. Il ne sera plus affiché.`}
      footer={
        <Button onClick={onClose}>J&apos;ai noté le mot de passe</Button>
      }
    >
      <div className="flex items-center gap-2 rounded-control border border-line bg-subtle px-3 py-2.5">
        <KeyRound className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
        <code
          className="min-w-0 flex-1 select-all break-all tabular-nums text-body text-ink"
          aria-label="Mot de passe généré"
        >
          {password ?? "—"}
        </code>
        <Button variant="outline" size="sm" onClick={copy} type="button">
          {copied ? (
            <Check className="h-4 w-4" aria-hidden="true" />
          ) : (
            <Copy className="h-4 w-4" aria-hidden="true" />
          )}
          {copied ? "Copié" : "Copier"}
        </Button>
      </div>

      <p className="mt-3 text-small text-muted">
        Le changement sera imposé à la première connexion : ce mot de passe
        provisoire ne peut pas servir durablement.
      </p>
    </Modal>
  );
}
