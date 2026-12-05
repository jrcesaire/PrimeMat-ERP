/**
 * Écran en attente d'implémentation.
 *
 * La phase 2 livre la coquille : la navigation, la session et la garde. Les
 * écrans de gestion arrivent aux phases 3 à 6. Plutôt qu'un faux tableau vide
 * ou des données inventées, chaque section annonce **ce qu'elle fera** et quand.
 * Un écran qui prétend fonctionner sans fonctionner coûte plus cher qu'un écran
 * qui annonce son état.
 */
import { Clock } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";

import { PageHeader } from "./page-header";

export function PlaceholderScreen({
  title,
  description,
  phase,
  points,
}: {
  title: string;
  description: string;
  /** Phase du plan d'implémentation qui livre l'écran. */
  phase: string;
  points: string[];
}) {
  return (
    <>
      <PageHeader title={title} description={description} />

      <Card>
        <div className="flex flex-wrap items-center gap-2">
          <Clock className="h-4 w-4 text-primary" aria-hidden="true" />
          <h2 className="text-title font-semibold text-ink">
            Écran prévu en {phase}
          </h2>
          <Badge variant="warning">En attente</Badge>
        </div>

        <p className="mt-2 text-body text-muted">
          Cette section est déjà accessible et gardée par les droits : la coquille,
          la session et l&apos;API sont livrées. Les actions ci-dessous seront
          disponibles avec l&apos;écran.
        </p>

        <ul className="mt-4 flex flex-col gap-1.5">
          {points.map((point) => (
            <li key={point} className="flex items-start gap-2 text-body text-ink">
              <span aria-hidden="true" className="mt-2 h-1 w-1 shrink-0 rounded-full bg-faint" />
              <span>{point}</span>
            </li>
          ))}
        </ul>

        <p className="mt-5 text-small text-faint">
          Détail des tâches :{" "}
          <span className="font-medium text-muted">
            docs/admin-backoffice/PLAN-IMPLEMENTATION-BACKOFFICE-ADMIN.md
          </span>{" "}
          (§8).
        </p>
      </Card>
    </>
  );
}
