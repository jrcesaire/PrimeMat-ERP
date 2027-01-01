/**
 * Paramètres — Apparence : affichage et image d'arrière-plan.
 *
 * La bibliothèque d'images est commune à l'entreprise (ajout et suppression
 * réservés à `setting:edit`) ; chacun choisit la sienne, sur son appareil.
 */
"use client";

import { useRef, useState } from "react";
import { Check, ImagePlus, Loader2, Trash2 } from "lucide-react";

import { DisplaySelector } from "@/components/dashboard/DisplaySelector";
import { useDisplay } from "@/components/providers/theme-provider";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { confirmDeleteOptions, useConfirm } from "@/components/ui/confirm";
import { usePermission } from "@/hooks/useAuth";
import {
  useBackgroundActions,
  useBackgroundChoice,
  useBackgrounds,
  useBackgroundThumb,
} from "@/hooks/useBackgrounds";
import { handleApiError } from "@/lib/api/client";
import { setBackgroundChoice } from "@/lib/background";
import { cn } from "@/lib/utils";

function Choice({
  label,
  image,
  selected,
  onSelect,
  onDelete,
}: {
  label: string;
  /** Valeur CSS `background-image`, `null` pendant le chargement. */
  image: string | null;
  selected: boolean;
  onSelect: () => void;
  onDelete?: () => void;
}) {
  return (
    <li className="relative">
      <button
        type="button"
        aria-pressed={selected}
        onClick={onSelect}
        className="block w-full rounded-control text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)] focus-visible:ring-offset-2"
      >
        <span
          className={cn(
            "flex aspect-video items-start rounded-control border-2 bg-subtle bg-cover bg-center p-2",
            selected ? "border-primary" : "border-line",
          )}
          style={image ? { backgroundImage: image } : undefined}
        >
          {selected && (
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-primary text-white">
              <Check className="h-4 w-4" aria-hidden="true" />
            </span>
          )}
        </span>
        <span className="mt-2 block text-body font-medium text-ink">{label}</span>
      </button>
      {onDelete && (
        <Button
          variant="outline"
          size="icon"
          onClick={onDelete}
          aria-label={`Supprimer ${label}`}
          title="Supprimer"
          className="absolute right-2 top-2"
        >
          <Trash2 className="h-4 w-4" />
        </Button>
      )}
    </li>
  );
}

function ImageChoice({ id, ...props }: { id: string } & Omit<Parameters<typeof Choice>[0], "image">) {
  const url = useBackgroundThumb(id);
  return <Choice {...props} image={url && `url("${url}")`} />;
}

export function AppearanceSettings() {
  const canEdit = usePermission()("setting:edit");
  const confirm = useConfirm();
  const { display } = useDisplay();
  const choice = useBackgroundChoice();
  const { data: backgrounds = [], isLoading, isError } = useBackgrounds();
  const { add, remove } = useBackgroundActions();
  const inputRef = useRef<HTMLInputElement>(null);
  const [error, setError] = useState("");

  const upload = async (files: File[]) => {
    setError("");
    for (const file of files) {
      try {
        const added = await add.mutateAsync(file);
        setBackgroundChoice(added.id);
      } catch (failure) {
        setError(`${file.name} : ${handleApiError(failure).message}`);
        return;
      }
    }
  };

  const drop = async (id: string, label: string) => {
    const { confirmed } = await confirm({
      ...confirmDeleteOptions(label),
      description:
        "L'image sera retirée pour toute l'entreprise. Les personnes qui l'utilisent retrouveront le dégradé d'origine.",
    });
    if (!confirmed) return;
    setError("");
    try {
      await remove.mutateAsync(id);
    } catch (failure) {
      setError(handleApiError(failure).message);
    }
  };

  // Image supprimée par quelqu'un d'autre : c'est bien le dégradé qui s'affiche.
  const selected = backgrounds.some((item) => item.id === choice) ? choice : null;

  return (
    <div className="space-y-6">
      <Card>
        <h2 className="text-title font-semibold text-ink">Affichage</h2>
        <p className="mb-4 mt-1 text-body text-muted">
          Votre choix, sur cet appareil. Vous pouvez en changer à tout moment.
        </p>
        <div className="max-w-sm">
          <DisplaySelector />
        </div>
      </Card>

      <Card>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-title font-semibold text-ink">Image d&apos;arrière-plan</h2>
            <p className="mt-1 max-w-prose text-body text-muted">
              Visible à travers les cartes en verre de l&apos;affichage Atelier. L&apos;image est
              voilée juste assez pour que le texte reste lisible.
            </p>
          </div>
          {canEdit && (
            <>
              <input
                ref={inputRef}
                type="file"
                multiple
                accept="image/jpeg,image/png,image/webp"
                aria-label="Images d'arrière-plan à ajouter"
                className="hidden"
                onChange={(event) => {
                  const files = Array.from(event.target.files ?? []);
                  event.target.value = "";
                  void upload(files);
                }}
              />
              <Button onClick={() => inputRef.current?.click()} disabled={add.isPending}>
                {add.isPending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <ImagePlus className="h-4 w-4" />
                )}
                {add.isPending ? "Envoi…" : "Ajouter des images"}
              </Button>
            </>
          )}
        </div>

        {display !== "atelier" && (
          <p className="mt-4 rounded-control bg-subtle p-4 text-body text-ink">
            L&apos;image n&apos;apparaît qu&apos;avec l&apos;affichage Atelier : choisissez-le
            ci-dessus pour la voir.
          </p>
        )}
        {error && (
          <p role="alert" className="mt-4 text-body text-danger">
            {error}
          </p>
        )}
        {isError && (
          <p role="alert" className="mt-4 text-body text-danger">
            Les images n&apos;ont pas pu être chargées. Actualisez la page pour réessayer.
          </p>
        )}

        <ul className="mt-6 grid grid-cols-1 gap-6 min-[420px]:grid-cols-2 xl:grid-cols-3">
          <Choice
            label="Dégradé d'origine"
            image="var(--default-image)"
            selected={selected === null}
            onSelect={() => setBackgroundChoice(null)}
          />
          {backgrounds.map((item, index) => {
            const label = `Image ${index + 1}`;
            return (
              <ImageChoice
                key={item.id}
                id={item.id}
                label={label}
                selected={selected === item.id}
                onSelect={() => setBackgroundChoice(item.id)}
                onDelete={canEdit ? () => void drop(item.id, label) : undefined}
              />
            );
          })}
          {isLoading && (
            <li className="aspect-video animate-pulse rounded-control bg-subtle" aria-hidden="true" />
          )}
        </ul>
        {canEdit && (
          <p className="mt-6 text-small text-muted">
            JPEG, PNG ou WebP, 8 Mo par image, 12 images au plus. Les images ajoutées sont
            proposées à toute l&apos;entreprise.
          </p>
        )}
      </Card>
    </div>
  );
}
