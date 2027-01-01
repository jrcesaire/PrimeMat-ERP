/** Lignes d'une écriture comptable : compte, débit, crédit. */
import type { EntryLine } from "@/lib/expenses";
import { formatNumber } from "@/lib/utils";

/** Case vide à zéro ; une annulation s'affiche en négatif. */
const amount = (value: number) => (value ? formatNumber(value, 2) : "");

export function EntryLines({ lines, caption }: { lines: EntryLine[]; caption: string }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-body">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
            <th scope="col" className="py-2 pr-3 font-semibold">Compte</th>
            <th scope="col" className="px-3 py-2 text-right font-semibold">Débit</th>
            <th scope="col" className="py-2 pl-3 text-right font-semibold">Crédit</th>
          </tr>
        </thead>
        <tbody>
          {lines.map((line, index) => (
            <tr key={index} className="border-b border-line last:border-0">
              <td className="py-2 pr-3">
                <span className="font-medium tabular-nums text-ink">{line.account_code}</span>{" "}
                <span className="text-muted">{line.account_name}</span>
              </td>
              <td className="whitespace-nowrap px-3 py-2 text-right tabular-nums text-ink">
                {amount(line.debit)}
              </td>
              <td className="whitespace-nowrap py-2 pl-3 text-right tabular-nums text-ink">
                {amount(line.credit)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
