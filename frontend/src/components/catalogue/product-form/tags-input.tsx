"use client";

import { useState } from "react";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";

/** Saisie d'étiquettes libres (Entrée ou virgule pour valider). */
export function TagsInput({
  value,
  onChange,
  placeholder,
  disabled,
}: {
  value: string[];
  onChange: (next: string[]) => void;
  placeholder?: string;
  disabled?: boolean;
}) {
  const [draft, setDraft] = useState("");

  const addTag = () => {
    const label = draft.trim().replace(/,$/, "");
    if (!label) return;
    if (!value.includes(label)) onChange([...value, label]);
    setDraft("");
  };

  return (
    <div
      className={cn(
        "flex min-h-10 flex-wrap items-center gap-1.5 rounded-control border border-line bg-surface px-2 py-1.5",
        disabled && "opacity-60",
      )}
    >
      {value.map((tag) => (
        <span
          key={tag}
          className="inline-flex items-center gap-1 rounded-chip bg-subtle px-2 py-0.5 text-small text-ink"
        >
          {tag}
          {!disabled && (
            <button
              type="button"
              className="text-faint hover:text-danger"
              title="Retirer l'étiquette"
              onClick={() => onChange(value.filter((item) => item !== tag))}
            >
              <X className="h-3 w-3" />
            </button>
          )}
        </span>
      ))}
      {!disabled && (
        <input aria-label="Étiquette"
          value={draft}
          placeholder={value.length === 0 ? placeholder : ""}
          className="h-7 min-w-[8rem] flex-1 bg-transparent text-body text-ink outline-none placeholder:text-faint"
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === ",") {
              event.preventDefault();
              addTag();
            } else if (event.key === "Backspace" && !draft && value.length) {
              onChange(value.slice(0, -1));
            }
          }}
          onBlur={addTag}
        />
      )}
    </div>
  );
}
