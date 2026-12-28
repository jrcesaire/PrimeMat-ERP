/**
 * Validation d'un formulaire de saisie, commune aux fenêtres (`FormDialog`) et
 * aux écrans (`FormPage`) : Entrée enregistre, et le premier champ fautif est
 * désigné par la bulle du navigateur.
 */
"use client";

import { useRef } from "react";

/** Champs où Entrée vaut « Enregistrer » ; les listes et cases gardent la leur. */
const ENTER_FIELDS =
  "input:not([type=checkbox]):not([type=radio]):not([type=file]):not([role=combobox])";

interface Options {
  onSubmit?: () => unknown;
  pending: boolean;
  submitDisabled: boolean;
  submitOnEnter: boolean;
}

export function useFormSubmit({ onSubmit, pending, submitDisabled, submitOnEnter }: Options) {
  const bodyRef = useRef<HTMLDivElement>(null);

  const submit = () => {
    const invalid = bodyRef.current?.querySelector<HTMLInputElement>(
      "input:invalid, select:invalid, textarea:invalid",
    );
    if (invalid) {
      invalid.reportValidity();
      return;
    }
    void onSubmit?.();
  };

  const handleKeyDown = (event: React.KeyboardEvent) => {
    const target = event.target as HTMLElement;
    if (
      event.key !== "Enter" ||
      !onSubmit ||
      !submitOnEnter ||
      pending ||
      submitDisabled ||
      event.defaultPrevented ||
      event.nativeEvent.isComposing ||
      // Un écran ouvert par-dessus remonte ses événements jusqu'ici.
      !bodyRef.current?.contains(target) ||
      !target.matches(ENTER_FIELDS)
    ) {
      return;
    }
    event.preventDefault();
    submit();
  };

  return { bodyRef, submit, handleKeyDown };
}
