/**
 * Graphique accompagné de ses valeurs, pour les lecteurs d'écran.
 *
 * Le dessin seul ne dit rien à qui ne le voit pas : il est masqué aux aides
 * techniques et remplacé par la liste des valeurs qu'il représente.
 */
import { cn } from "@/lib/utils";

export function ChartFigure({
  label,
  values,
  className,
  children,
}: {
  /** Ce que montre le graphique. */
  label: string;
  /** Valeurs lues à la place du dessin. */
  values: { name: string; value: string }[];
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <figure>
      <div aria-hidden="true" className={cn("h-64", className)}>
        {children}
      </div>
      <figcaption className="sr-only">
        {label}
        <ul>
          {values.map((item, index) => (
            <li key={`${item.name}-${index}`}>
              {item.name} : {item.value}
            </li>
          ))}
        </ul>
      </figcaption>
    </figure>
  );
}
