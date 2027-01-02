/**
 * État du poste relais dans l'en-tête : en ligne ou non, ce qui reste à
 * envoyer, et synchronisation à la demande. Rien ne s'affiche sur le serveur.
 */
"use client";

import { RefreshCw, Wifi, WifiOff } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useRelayStatus, useRelaySync } from "@/hooks/useRelay";
import { formatMoment, pendingLabel, relayAlert, relayBadge } from "@/lib/relay";

export function RelayIndicator() {
  const { data: status } = useRelayStatus();
  const sync = useRelaySync();
  if (!status?.relay) return null;

  const badge = relayBadge(status);
  const alert = relayAlert(status);
  const Icon = status.online ? Wifi : WifiOff;
  const count = status.pending.length;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label={`Poste relais : ${badge.text}. ${pendingLabel(count)}`}
        className="flex h-10 shrink-0 items-center rounded-control px-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
      >
        <Badge variant={badge.variant} className="gap-1.5 py-1">
          <Icon className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="hidden sm:inline">{badge.text}</span>
          {count > 0 && <span className="tabular-nums">({count})</span>}
        </Badge>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" sideOffset={8} className="w-80 max-w-[calc(100vw-2rem)] p-4">
        <div className="space-y-3">
          <div>
            <p className="text-body font-semibold text-ink">Poste relais {status.agency_name}</p>
            <p className="text-small text-muted">
              Dernière synchronisation : {formatMoment(status.last_sync_at)}
            </p>
          </div>
          {alert && (
            <p role="alert" className="rounded-control bg-danger-soft px-3 py-2 text-small text-danger">
              {alert}
            </p>
          )}
          {status.last_error && (
            <p role="alert" className="rounded-control bg-warning-soft px-3 py-2 text-small text-warning">
              {status.last_error}
            </p>
          )}
          <div>
            <p className="text-small font-medium text-ink">{pendingLabel(count)}</p>
            {count > 0 && (
              <ul className="mt-1 max-h-48 space-y-1 overflow-y-auto text-small text-muted">
                {status.pending.map((item, index) => (
                  <li key={index}>
                    {item.label}
                    {item.error && <span className="block text-danger">{item.error}</span>}
                  </li>
                ))}
              </ul>
            )}
          </div>
          <Button
            variant="outline"
            className="w-full gap-1.5"
            disabled={sync.isPending}
            onClick={() => sync.mutate()}
          >
            <RefreshCw className="h-4 w-4" />
            Synchroniser maintenant
          </Button>
        </div>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
