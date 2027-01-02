/** RIB, mobile money et QR de paiement, dans la fiche de l'entreprise. */
"use client";

import { useId, useRef, useState } from "react";
import { QrCode, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { readImage } from "@/lib/image-file";
import type { PaymentInfo } from "@/lib/types";

const FIELDS: [Exclude<keyof PaymentInfo, "qr">, string, number, string?][] = [
  ["bank_name", "Banque", 120],
  ["account_holder", "Titulaire du compte", 200],
  ["rib", "RIB", 60, "Code banque, guichet, compte, clé"],
  ["iban", "IBAN", 60],
  ["swift", "Code SWIFT / BIC", 20],
  ["mobile_operator", "Opérateur mobile money", 60, "Ex : Wave, Orange Money"],
  ["mobile_number", "Numéro mobile money", 40],
];

/** Net à l'impression, sans alourdir la fiche de l'entreprise. */
const QR_SIDE = 800;

export function PaymentInfoFields({
  value,
  disabled,
  onChange,
}: {
  value: PaymentInfo;
  disabled: boolean;
  onChange: (patch: PaymentInfo) => void;
}) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<string | null>(null);

  return (
    <div>
      <h3 className="text-body font-semibold uppercase tracking-wide text-muted">
        Informations de paiement
      </h3>
      <p className="mb-3 mt-1 text-small text-muted">
        Imprimées sur les devis et les factures. Un champ vide n&apos;apparaît pas.
      </p>
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {FIELDS.map(([key, label, maxLength, placeholder]) => (
          <div key={key}>
            <label htmlFor={`${id}-${key}`} className="mb-1 block text-body font-medium text-muted">
              {label}
            </label>
            <Input
              id={`${id}-${key}`}
              value={value[key] ?? ""}
              disabled={disabled}
              maxLength={maxLength}
              placeholder={placeholder}
              onChange={(event) => onChange({ [key]: event.target.value })}
            />
          </div>
        ))}
      </div>

      <div className="mt-6 flex items-center gap-4">
        {value.qr ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={value.qr}
            alt="QR de paiement"
            className="h-28 w-28 rounded-control border border-line bg-surface object-contain p-1"
          />
        ) : (
          <div className="flex h-28 w-28 shrink-0 items-center justify-center rounded-control border-2 border-dashed border-line text-faint">
            <QrCode className="h-8 w-8" aria-hidden="true" />
          </div>
        )}
        <div className="space-y-2">
          <p className="text-body font-medium text-muted">QR de paiement mobile</p>
          {!disabled && (
            <>
              <div className="flex gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => input.current?.click()}
                >
                  {value.qr ? "Changer le QR" : "Ajouter un QR"}
                </Button>
                {value.qr && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => onChange({ qr: null })}
                  >
                    <Trash2 className="mr-1 h-4 w-4" aria-hidden="true" />
                    Retirer
                  </Button>
                )}
              </div>
              <p className="text-small text-faint">
                Image PNG ou JPG fournie par votre opérateur, cadrée sur le QR.
              </p>
            </>
          )}
          {error && (
            <p role="alert" className="text-small text-danger">
              {error}
            </p>
          )}
          <input
            ref={input}
            type="file"
            accept="image/png,image/jpeg"
            aria-label="Image du QR de paiement"
            className="hidden"
            onChange={async (event) => {
              const file = event.target.files?.[0];
              event.target.value = "";
              if (!file) return;
              try {
                const { src } = await readImage(file, QR_SIDE);
                setError(null);
                onChange({ qr: src });
              } catch (reason) {
                setError((reason as Error).message);
              }
            }}
          />
        </div>
      </div>
    </div>
  );
}
