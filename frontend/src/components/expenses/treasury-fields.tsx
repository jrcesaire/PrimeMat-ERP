/** Mode de paiement et compte qui paie réellement. */
"use client";

import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import {
  CREDIT,
  PAYMENT_METHODS,
  treasuryFor,
  type ExpenseOptions,
} from "@/lib/expenses";

export interface TreasuryValue {
  method: string;
  /** `null` : compte par défaut du mode de paiement. */
  accountId: number | null;
}

export function TreasuryFields({
  value,
  onChange,
  options,
  allowCredit = false,
}: {
  value: TreasuryValue;
  onChange: (value: TreasuryValue) => void;
  options: ExpenseOptions | undefined;
  allowCredit?: boolean;
}) {
  const accounts = treasuryFor(options, value.method);
  const fallback = options?.default_accounts[value.method === "check" ? "bank" : value.method];
  return (
    <>
      <Field label="Paiement" required>
        {({ id }) => (
          <Select
            id={id}
            value={value.method}
            onChange={(event) => {
              const method = event.target.value;
              onChange({ method, accountId: treasuryFor(options, method)[0]?.id ?? null });
            }}
          >
            {Object.entries(PAYMENT_METHODS).map(([key, label]) => (
              <option key={key} value={key}>{label}</option>
            ))}
            {allowCredit && <option value={CREDIT}>À payer plus tard</option>}
          </Select>
        )}
      </Field>
      {value.method !== CREDIT && (
        <Field label="Compte qui paie" required>
          {({ id }) => (
            <Select
              id={id}
              value={value.accountId ?? ""}
              onChange={(event) =>
                onChange({ ...value, accountId: Number(event.target.value) || null })
              }
            >
              {accounts.map((account) => (
                <option key={account.id} value={account.id}>
                  {account.name} ({account.account_code})
                </option>
              ))}
              {!accounts.some((account) => account.account_code === fallback) && (
                <option value="">Compte par défaut{fallback ? ` (${fallback})` : ""}</option>
              )}
            </Select>
          )}
        </Field>
      )}
    </>
  );
}
