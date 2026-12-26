/**
 * Assistant IA — conversation d'ajustement du brouillon.
 */
"use client";

import { useEffect, useRef, useState } from "react";
import { Send, Undo2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import type { AiQuoteRequest } from "@/lib/ai-quotes";
import { cn } from "@/lib/utils";

const EXAMPLES = [
  "Mets 50 sacs de ciment",
  "Ajoute 5 % de remise sur tout",
  "Remplace le fer de 10 par du fer de 12",
];

export function RequestChat({
  request,
  locked,
  busy,
  pendingMessage,
  onSend,
  onUndo,
}: {
  request: AiQuoteRequest;
  locked: boolean;
  busy: boolean;
  /** Message envoyé, dont la réponse est attendue. */
  pendingMessage: string | null;
  /** Résout à `false` si l'envoi a échoué : le texte est alors conservé. */
  onSend: (message: string) => Promise<boolean>;
  onUndo: () => void;
}) {
  const [text, setText] = useState("");
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight });
  }, [request.messages.length, pendingMessage]);

  const send = async () => {
    const message = text.trim();
    if (!message || busy || locked) return;
    setText("");
    if (!(await onSend(message))) setText(message);
  };

  return (
    <Card className="flex max-h-[70vh] min-h-96 flex-col p-0 lg:sticky lg:top-4">
      <div className="flex items-center justify-between border-b border-line px-4 py-3">
        <h2 className="text-title font-semibold text-ink">Ajuster le devis</h2>
        <Button
          variant="ghost"
          size="sm"
          disabled={!request.can_undo || busy || locked}
          onClick={onUndo}
        >
          <Undo2 className="h-4 w-4" aria-hidden="true" />
          Annuler
        </Button>
      </div>

      <div ref={listRef} className="flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite">
        {request.messages.map((message, index) => (
          <Bubble key={index} mine={message.role === "user"} text={message.text} />
        ))}
        {pendingMessage !== null && (
          <>
            <Bubble mine text={pendingMessage} />
            <p className="text-small text-muted">Modification en cours…</p>
          </>
        )}
        {!locked && request.messages.every((m) => m.role !== "user") && pendingMessage === null && (
          <div className="flex flex-wrap gap-2">
            {EXAMPLES.map((example) => (
              <button
                key={example}
                type="button"
                onClick={() => setText(example)}
                className="rounded-chip border border-line px-2 py-1 text-small text-muted hover:border-primary hover:text-ink"
              >
                {example}
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="flex items-end gap-2 border-t border-line p-3">
        <Textarea
          rows={2}
          value={text}
          maxLength={2000}
          disabled={locked}
          aria-label="Message à l’assistant"
          placeholder={locked ? "Ce devis n’est plus un brouillon" : "Écrivez une modification…"}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              void send();
            }
          }}
        />
        <Button
          size="icon"
          className="shrink-0"
          aria-label="Envoyer"
          disabled={!text.trim() || busy || locked}
          onClick={send}
        >
          <Send className="h-4 w-4" />
        </Button>
      </div>
    </Card>
  );
}

function Bubble({ mine, text }: { mine: boolean; text: string }) {
  return (
    <p
      className={cn(
        "w-fit max-w-[90%] whitespace-pre-wrap break-words rounded-card px-3 py-2 text-body",
        mine ? "ml-auto bg-primary-soft text-ink" : "bg-subtle text-ink",
      )}
    >
      {text}
    </p>
  );
}
