/**
 * Miniature d'un produit.
 *
 * L'image est protégée par le JWT : elle est chargée en blob via axios (un
 * `<img src>` direct n'enverrait pas l'en-tête Authorization), puis exposée
 * sous forme d'URL objet. En l'absence d'image (ou en cas d'erreur), l'icône
 * « colis » sert de repli, comme avant l'ajout des photos.
 */
"use client";

import { useEffect, useState } from "react";
import { Package } from "lucide-react";
import { useProductImageBlob } from "@/hooks/useCatalogue";
import { cn } from "@/lib/utils";

export function ProductThumb({
  productId,
  imageKey,
  alt,
  className,
  iconClassName,
}: {
  productId: number;
  imageKey?: string | null;
  alt?: string;
  className?: string;
  iconClassName?: string;
}) {
  const { data: blob, isError } = useProductImageBlob(productId, imageKey);
  const [src, setSrc] = useState<string | null>(null);
  const [broken, setBroken] = useState(false);

  useEffect(() => {
    setBroken(false);
  }, [imageKey]);

  useEffect(() => {
    if (!blob) {
      setSrc(null);
      return;
    }
    const url = URL.createObjectURL(blob);
    setSrc(url);
    return () => URL.revokeObjectURL(url);
  }, [blob]);

  const showImage = Boolean(src) && !broken && !isError;

  return (
    <div
      className={cn(
        "flex shrink-0 items-center justify-center overflow-hidden",
        className,
      )}
    >
      {showImage ? (
        // eslint-disable-next-line @next/next/no-img-element -- blob local, pas d'optimisation Next possible
        <img
          src={src ?? undefined}
          alt={alt ?? "Image du produit"}
          className="h-full w-full object-cover"
          onError={() => setBroken(true)}
        />
      ) : (
        <Package className={cn("h-6 w-6 text-muted", iconClassName)} />
      )}
    </div>
  );
}
