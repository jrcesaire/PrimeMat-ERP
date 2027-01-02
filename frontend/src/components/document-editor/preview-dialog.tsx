/** Devis d'exemple imprimé avec le modèle en cours, avant enregistrement. */
"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs } from "@/components/ui/tabs";
import { fetchDraftPreview } from "@/hooks/useDocumentDesign";
import type { Design } from "@/lib/document-design";

type Length = "short" | "long";

export function PreviewDialog({ design, onClose }: { design: Design; onClose: () => void }) {
  const [length, setLength] = useState<Length>("short");
  const [openedAt] = useState(() => Date.now());
  const { data, isError, isFetching, refetch } = useQuery({
    queryKey: ["document-draft-preview", openedAt, length],
    gcTime: 0,
    staleTime: Infinity,
    retry: false,
    queryFn: () => fetchDraftPreview(design, length === "long"),
  });
  const [image, setImage] = useState<{ blob: Blob; url: string } | null>(null);
  useEffect(() => {
    if (!data) return;
    const url = URL.createObjectURL(data);
    setImage({ blob: data, url });
    return () => URL.revokeObjectURL(url);
  }, [data]);

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-4xl">
        <div className="pr-8">
          <DialogTitle>Aperçu imprimé</DialogTitle>
          <DialogDescription>
            Devis d&apos;exemple avec vos modifications, même non enregistrées.
          </DialogDescription>
        </div>
        <Tabs
          value={length}
          onChange={setLength}
          items={[
            { key: "short", label: "Devis court" },
            { key: "long", label: "Devis de plusieurs pages" },
          ]}
        />
        {image && image.blob === data ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={image.url}
            alt="Devis d'exemple imprimé avec ce modèle"
            className="h-auto w-full border border-line"
          />
        ) : isError && !isFetching ? (
          <div className="space-y-3 py-10 text-center">
            <p role="alert" className="text-body text-danger">
              L&apos;aperçu n&apos;a pas pu être préparé.
            </p>
            <Button size="sm" variant="outline" onClick={() => void refetch()}>
              Réessayer
            </Button>
          </div>
        ) : (
          <div role="status">
            <Skeleton className="aspect-[210/297] w-full" />
            <span className="sr-only">Préparation de l&apos;aperçu…</span>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
