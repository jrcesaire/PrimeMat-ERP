/**
 * Champ « image » du formulaire produit.
 *
 * Aperçu immédiat du fichier choisi (blob local), ou de l'image enregistrée en
 * édition. Le fichier n'est téléversé qu'après l'enregistrement du produit
 * (l'API exige son identifiant) ; ce composant ne fait que la sélection et la
 * validation côté client.
 */
"use client";

import { useEffect, useRef, useState } from "react";
import { Camera, Plus, RefreshCcw, X } from "lucide-react";
import { ProductThumb } from "@/components/catalogue/product-thumb";
import { cn } from "@/lib/utils";

const ACCEPTED_TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 5 * 1024 * 1024;

export function ProductImageField({
  file,
  existingKey,
  productId,
  removed,
  disabled,
  onFileChange,
  onRemove,
}: {
  file: File | null;
  existingKey?: string | null;
  productId?: number | null;
  removed: boolean;
  disabled?: boolean;
  onFileChange: (file: File | null) => void;
  onRemove: () => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!file) {
      setPreview(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const openPicker = () => {
    if (disabled) return;
    setError(null);
    inputRef.current?.click();
  };

  const handleFiles = (files: FileList | null) => {
    const candidate = files?.[0];
    if (!candidate) return;
    if (!ACCEPTED_TYPES.includes(candidate.type)) {
      setError("Format non pris en charge : utilisez JPG, PNG ou WebP.");
      return;
    }
    if (candidate.size > MAX_BYTES) {
      setError("L'image ne doit pas dépasser 5 Mo.");
      return;
    }
    setError(null);
    onFileChange(candidate);
  };

  const hasImage = Boolean(preview) || (Boolean(existingKey) && !removed);

  return (
    <div className="w-32">
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED_TYPES.join(",")}
        className="hidden"
        disabled={disabled}
        onChange={(event) => {
          handleFiles(event.target.files);
          event.target.value = "";
        }}
      />

      <div
        className={cn(
          "group relative flex h-28 w-28 items-center justify-center overflow-hidden rounded-control border-2 border-dashed border-line bg-subtle/60 transition-colors",
          !disabled && "cursor-pointer hover:border-primary/60",
          hasImage && "border-solid border-line",
        )}
        onClick={openPicker}
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-label={hasImage ? "Remplacer l'image du produit" : "Ajouter une image"}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            openPicker();
          }
        }}
      >
        {preview ? (
          // eslint-disable-next-line @next/next/no-img-element -- aperçu blob local
          <img src={preview} alt="Aperçu de l'image" className="h-full w-full object-cover" />
        ) : hasImage && productId ? (
          <ProductThumb
            productId={productId}
            imageKey={existingKey}
            alt="Image du produit"
            className="h-full w-full"
            iconClassName="h-6 w-6"
          />
        ) : (
          <div className="flex flex-col items-center gap-1 text-faint">
            <Camera className="h-6 w-6" />
            <Plus className="h-4 w-4" />
          </div>
        )}

        {hasImage && !disabled && (
          <div className="absolute inset-0 flex items-center justify-center gap-1 bg-black/45 opacity-0 transition-opacity group-hover:opacity-100">
            <span className="rounded-full bg-surface/90 p-1.5 text-ink" title="Remplacer">
              <RefreshCcw className="h-3.5 w-3.5" />
            </span>
            <button
              type="button"
              className="rounded-full bg-surface/90 p-1.5 text-danger"
              title="Retirer l'image"
              onClick={(event) => {
                event.stopPropagation();
                onRemove();
                onFileChange(null);
              }}
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </div>

      <p className="mt-1.5 text-tiny leading-tight text-faint">
        JPG, PNG ou WebP — 5 Mo max.
      </p>
      {error && <p className="mt-1 text-tiny leading-tight text-danger">{error}</p>}
    </div>
  );
}
