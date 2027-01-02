/**
 * Première ouverture d'un poste relais : rattachement à une succursale avec
 * l'adresse du serveur et le code donné par l'administrateur.
 */
"use client";

import { useEffect, useState } from "react";
import { Loader2, RadioTower } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { useRelayPair } from "@/hooks/useRelay";
import { useSetupStatus } from "@/hooks/useSetup";
import { handleApiError } from "@/lib/api/client";

export default function SetupRelayPage() {
  const { data: status, refetch } = useSetupStatus();
  const pair = useRelayPair();
  const [address, setAddress] = useState("");
  const [code, setCode] = useState("");
  const step = status?.relay;
  const receiving = step === "receiving" || (pair.isSuccess && step !== "ready");

  useEffect(() => {
    if (!receiving) return;
    const timer = setInterval(() => refetch(), 2_000);
    return () => clearInterval(timer);
  }, [receiving, refetch]);

  useEffect(() => {
    if (status && (status.relay === null || status.relay === "ready")) {
      window.location.replace("/login");
    }
  }, [status]);

  return (
    <main className="flex min-h-screen items-center justify-center bg-canvas p-4">
      <div className="w-full max-w-md space-y-6 rounded-card border border-line bg-surface p-8">
        <div className="space-y-2">
          <RadioTower className="h-8 w-8 text-primary" aria-hidden="true" />
          <h1 className="text-heading font-semibold text-ink">Poste relais</h1>
          <p className="text-body text-muted">
            {receiving
              ? "Ce poste reçoit les données de sa succursale. Gardez internet jusqu'à la fin."
              : "Rattachez ce poste à sa succursale. Internet est nécessaire pour cette étape."}
          </p>
        </div>
        {!status || receiving ? (
          <p role="status" className="flex items-center gap-2 text-body text-ink">
            <Loader2 className="h-5 w-5 animate-spin text-primary" aria-hidden="true" />
            {receiving ? "Réception en cours…" : "Chargement…"}
          </p>
        ) : (
          <form
            className="space-y-4"
            onSubmit={(event) => {
              event.preventDefault();
              pair.mutate({ server_url: address, code }, { onSuccess: () => refetch() });
            }}
          >
            <Field label="Adresse du serveur" hint="Celle que vous ouvrez d'habitude pour l'ERP.">
              {({ id, describedBy }) => (
                <Input
                  id={id}
                  aria-describedby={describedBy}
                  value={address}
                  inputMode="url"
                  autoComplete="off"
                  placeholder="https://"
                  onChange={(event) => setAddress(event.target.value)}
                />
              )}
            </Field>
            <Field label="Code" hint="Dans l'ERP du serveur : Paramètres, Postes relais.">
              {({ id, describedBy }) => (
                <Input
                  id={id}
                  aria-describedby={describedBy}
                  value={code}
                  autoComplete="off"
                  maxLength={20}
                  className="uppercase tracking-widest"
                  onChange={(event) => setCode(event.target.value)}
                />
              )}
            </Field>
            {pair.error && <Notice tone="danger">{handleApiError(pair.error).message}</Notice>}
            <Button
              type="submit"
              className="w-full"
              disabled={pair.isPending || address.trim().length < 3 || code.trim().length < 5}
            >
              {pair.isPending ? "Rattachement…" : "Rattacher ce poste"}
            </Button>
          </form>
        )}
      </div>
    </main>
  );
}
