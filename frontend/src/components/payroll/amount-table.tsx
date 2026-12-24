/**
 * Tableau d'une déclaration de paie : montants alignés à droite en chiffres de
 * largeur fixe, et ligne de total sur un fond qui reste lisible dans les deux
 * thèmes.
 */
import { TableHeadRow, TableRow, Td, Th } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { cn } from "@/lib/utils";

export interface AmountColumn<T> {
  header: string;
  render: (row: T) => React.ReactNode;
  /** Colonne de texte, alignée à gauche (nom, code…). */
  text?: boolean;
  /** Montant principal de la ligne. */
  strong?: boolean;
  /** Contenu de la ligne de total. */
  total?: React.ReactNode;
}

export function AmountTable<T>({
  label,
  columns,
  rows,
  rowKey,
  emptyLabel = "Aucune ligne pour cette déclaration.",
}: {
  /** Nom du tableau pour les lecteurs d'écran. */
  label: string;
  columns: AmountColumn<T>[];
  rows: T[];
  rowKey: (row: T) => string | number;
  emptyLabel?: string;
}) {
  if (rows.length === 0) return <EmptyState title={emptyLabel} />;

  const align = (column: AmountColumn<T>) =>
    column.text ? "text-left" : "whitespace-nowrap text-right tabular-nums";
  const hasTotal = columns.some((column) => column.total !== undefined);

  return (
    // Focalisable : le tableau défile au clavier sur un écran étroit.
    <div
      role="region"
      aria-label={label}
      tabIndex={0}
      className="overflow-x-auto focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary"
    >
      <table className="w-full text-body">
        <thead>
          <TableHeadRow>
            {columns.map((column) => (
              <Th key={column.header} className={column.text ? undefined : "text-right"}>
                {column.header}
              </Th>
            ))}
          </TableHeadRow>
        </thead>
        <tbody>
          {rows.map((row) => (
            <TableRow key={rowKey(row)}>
              {columns.map((column) => (
                <Td
                  key={column.header}
                  className={cn(align(column), column.strong && "font-semibold")}
                >
                  {column.render(row)}
                </Td>
              ))}
            </TableRow>
          ))}
        </tbody>
        {hasTotal && (
          <tfoot>
            <tr className="border-t-2 border-line bg-subtle">
              {columns.map((column) => (
                <Td key={column.header} className={cn(align(column), "font-semibold")}>
                  {column.total}
                </Td>
              ))}
            </tr>
          </tfoot>
        )}
      </table>
    </div>
  );
}

/** En-tête d'une déclaration : titre et chiffres clés. */
export function DeclarationHeading({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="border-b border-line px-4 py-3">
      <h2 className="text-body font-semibold text-ink">{title}</h2>
      <p className="text-small text-muted">{children}</p>
    </div>
  );
}
