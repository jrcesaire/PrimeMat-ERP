/**
 * Champ de formulaire complet — libellé, marque de requis, aide et erreur.
 *
 * L'anatomie est centralisée ici (conventions §5.5) : le libellé et le message
 * sont reliés au contrôle par `id` / `aria-describedby`, et l'erreur est
 * annoncée (`role="alert"`). Le contrôle reçoit `id`, `describedBy` et `invalid`
 * par la fonction enfant, et les applique à `Input` / `Textarea` / `Select`.
 */
"use client";

import { useId } from "react";

import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

export interface FieldRenderProps {
  /** À poser sur le contrôle : `id={id}`. */
  id: string;
  /** À poser sur le contrôle : `aria-describedby={describedBy}`. */
  describedBy?: string;
  /** À poser sur le contrôle : `invalid={invalid}`. */
  invalid: boolean;
}

export interface FieldProps {
  label: string;
  /** Identifiant explicite du contrôle ; généré automatiquement sinon. */
  htmlFor?: string;
  required?: boolean;
  /** Aide affichée sous le contrôle quand il n'y a pas d'erreur. */
  hint?: string;
  /** Message d'erreur ; remplace l'aide et signale le contrôle. */
  error?: string;
  className?: string;
  children: (props: FieldRenderProps) => React.ReactNode;
}

export function Field({
  label,
  htmlFor,
  required = false,
  hint,
  error,
  className,
  children,
}: FieldProps) {
  const generatedId = useId();
  const id = htmlFor ?? generatedId;
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [errorId, hintId].filter(Boolean).join(" ") || undefined;

  return (
    <div className={cn("space-y-1.5", className)}>
      <Label htmlFor={id}>
        {label}
        {required && (
          <span className="ml-0.5 text-danger" aria-hidden="true">
            *
          </span>
        )}
      </Label>

      {children({ id, describedBy, invalid: Boolean(error) })}

      {error ? (
        <p id={errorId} role="alert" className="text-tiny font-medium text-danger">
          {error}
        </p>
      ) : hint ? (
        <p id={hintId} className="text-tiny text-muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
}
