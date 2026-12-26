/**
 * Assistant IA — envoi de la demande : texte collé, photo ou document.
 */
"use client";

import { useEffect, useRef, useState } from "react";
import { FileText, ImageUp, Sparkles, X } from "lucide-react";
import { ClientAutocomplete } from "@/components/crm/client-autocomplete";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { useAnalyzeRequest } from "@/hooks/useAiQuotes";
import { ACCEPTED_FILES, fileProblem, type AiStatus } from "@/lib/ai-quotes";
import { handleApiError } from "@/lib/api/client";
import { cn } from "@/lib/utils";

export function RequestForm({
  status,
  onCreated,
}: {
  status: AiStatus;
  onCreated: (requestId: number) => void;
}) {
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [partnerId, setPartnerId] = useState<number | null>(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const analyze = useAnalyzeRequest();
  const busy = analyze.isPending;

  useEffect(() => {
    if (!file || !file.type.startsWith("image/")) {
      setPreview(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const chooseFile = (next: File | undefined) => {
    if (!next || busy) return;
    const problem = fileProblem(next, status.max_upload_mb);
    setError(problem);
    if (!problem) setFile(next);
  };

  const submit = async () => {
    setError(null);
    try {
      const request = await analyze.mutateAsync({ text, file, partnerId });
      onCreated(request.id);
    } catch (err) {
      setError(handleApiError(err).message);
    }
  };

  return (
    <Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <div>
          <label htmlFor="ai-text" className="mb-1 block text-body font-medium text-ink">
            Texte de la demande
          </label>
          <Textarea
            id="ai-text"
            rows={9}
            value={text}
            disabled={busy}
            onChange={(e) => setText(e.target.value)}
            onPaste={(e) => {
              // Capture d'écran collée : traitée comme un fichier.
              const pasted = e.clipboardData.files[0];
              if (pasted) {
                e.preventDefault();
                chooseFile(pasted);
              }
            }}
            placeholder={"Collez le message du client :\n20 sacs de ciment\n30 barres de fer de 10\n10 tôles bac bleues de 6 m"}
          />
        </div>

        <div>
          <p className="mb-1 text-body font-medium text-ink">Photo ou document</p>
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPTED_FILES}
            className="hidden"
            aria-label="Photo ou document"
            onChange={(e) => {
              chooseFile(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          {file ? (
            <div className="flex items-start gap-3 rounded-control border border-line p-3">
              {preview ? (
                // eslint-disable-next-line @next/next/no-img-element -- aperçu local (blob)
                <img src={preview} alt="Aperçu de la demande" className="max-h-40 rounded-chip" />
              ) : (
                <FileText className="h-6 w-6 shrink-0 text-primary" aria-hidden="true" />
              )}
              <span className="min-w-0 flex-1 break-words text-body text-ink">{file.name}</span>
              <Button
                variant="ghost"
                size="sm"
                disabled={busy}
                aria-label="Retirer le fichier"
                onClick={() => setFile(null)}
              >
                <X className="h-4 w-4" />
              </Button>
            </div>
          ) : (
            <button
              type="button"
              disabled={busy}
              onClick={() => inputRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                chooseFile(e.dataTransfer.files[0]);
              }}
              className={cn(
                "flex w-full flex-col items-center justify-center gap-2 rounded-control border border-dashed border-line px-4 py-10 text-center text-body text-muted transition-colors hover:border-primary hover:text-ink",
                dragging && "border-primary bg-primary-soft text-ink",
              )}
            >
              <ImageUp className="h-6 w-6 text-primary" aria-hidden="true" />
              <span>Choisissez un fichier ou déposez-le ici</span>
              <span className="text-small text-faint">
                Photo, PDF, Word, Excel ou CSV, {status.max_upload_mb} Mo maximum
              </span>
            </button>
          )}
        </div>
      </div>

      <div className="mt-6 grid items-end gap-4 lg:grid-cols-2">
        <div>
          <p className="mb-1 text-body font-medium text-ink">Client (facultatif)</p>
          <ClientAutocomplete value={partnerId} onChange={setPartnerId} />
        </div>
        <div className="flex justify-end">
          <Button loading={busy} disabled={!text.trim() && !file} onClick={submit}>
            {!busy && <Sparkles className="h-4 w-4" aria-hidden="true" />}
            {busy ? "Lecture de la demande…" : "Créer le brouillon"}
          </Button>
        </div>
      </div>

      {error && <Alert className="mt-4 border-danger/30 bg-danger-soft text-danger">{error}</Alert>}
      <p className="mt-4 text-small text-faint">
        {status.local
          ? "La demande est lue par le modèle installé dans l’entreprise : elle ne part pas sur Internet."
          : `La demande est transmise à ${status.host} pour être lue. Les prix du catalogue ne sont pas envoyés.`}
      </p>
    </Card>
  );
}
