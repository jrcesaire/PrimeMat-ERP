/**
 * Paramètres › Assistant IA — fournisseur, adresse, clé et modèle.
 *
 * La clé est renvoyée masquée par le serveur. Il l'oublie quand l'adresse
 * change, pour ne pas la transmettre à un autre service.
 */
"use client";

import { useState } from "react";
import { PlugZap, Save } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { Select } from "@/components/ui/select";
import {
  useAiSettings,
  useSaveAiSettings,
  useTestAiSettings,
  type AiSettings,
  type AiSettingsInput,
} from "@/hooks/useAiSettings";
import { usePermission } from "@/hooks/useAuth";
import { AI_PROVIDERS, OTHER_PROVIDER, providerOf } from "@/lib/ai-providers";
import { handleApiError } from "@/lib/api/client";

type Message = { tone: "success" | "danger"; text: string };

export function AiSettingsForm() {
  const { data, error } = useAiSettings();
  if (error) return <Notice tone="danger">{handleApiError(error).message}</Notice>;
  if (!data) return <p className="text-body text-muted">Chargement des paramètres…</p>;
  return <SettingsCard saved={data} />;
}

const inputOf = (s: AiSettings): AiSettingsInput => ({
  api_format: s.api_format,
  base_url: s.base_url,
  api_key: s.api_key,
  model: s.model,
  timeout_seconds: s.timeout_seconds,
});

function SettingsCard({ saved }: { saved: AiSettings }) {
  const canEdit = usePermission()("setting:edit");
  const save = useSaveAiSettings();
  const test = useTestAiSettings();
  const [form, setForm] = useState<AiSettingsInput>(() => inputOf(saved));
  const [provider, setProvider] = useState(() => providerOf(saved.api_format, saved.base_url));
  const [models, setModels] = useState<string[]>([]);
  const [message, setMessage] = useState<Message | null>(null);

  const preset = AI_PROVIDERS.find((p) => p.key === provider);
  const busy = save.isPending || test.isPending;
  const set = (changes: Partial<AiSettingsInput>) => {
    setMessage(null);
    setForm((current) => ({ ...current, ...changes }));
  };

  const chooseProvider = (key: string) => {
    const next = AI_PROVIDERS.find((p) => p.key === key);
    setProvider(key);
    setModels([]);
    // Clé et modèle appartiennent au fournisseur quitté.
    set({
      api_format: next?.apiFormat ?? "openai",
      base_url: next?.baseUrl ?? "",
      api_key: "",
      model: "",
    });
  };

  const run = async (action: () => Promise<Message>) => {
    setMessage(null);
    try {
      setMessage(await action());
    } catch (err) {
      setMessage({ tone: "danger", text: handleApiError(err).message });
    }
  };

  const onTest = () =>
    run(async () => {
      const result = await test.mutateAsync(form);
      setModels(result.models);
      const askModel = !form.model && result.models.length > 0;
      return { tone: result.ok || askModel ? "success" : "danger", text: result.message };
    });

  const onSave = () =>
    run(async () => {
      const result = inputOf(await save.mutateAsync(form));
      setForm(result);
      // Essai immédiat : un modèle inutilisable se découvre ici, pas sur un devis.
      const check = await test.mutateAsync(result);
      setModels(check.models);
      return check.ok
        ? { tone: "success", text: `Réglages enregistrés. ${check.message}` }
        : {
            tone: "danger",
            text: `Réglages enregistrés, mais l’assistant ne fonctionnera pas. ${check.message}`,
          };
    });

  return (
    <Card>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          void onSave();
        }}
      >
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-title font-semibold text-ink">Fournisseur</h2>
          <Badge variant={saved.configured ? "success" : "warning"}>
            {saved.configured ? "Configuré" : "Non configuré"}
          </Badge>
        </div>

        <fieldset disabled={!canEdit || busy} className="grid gap-4 sm:grid-cols-2">
          <Field label="Service">
            {({ id }) => (
              <Select id={id} value={provider} onChange={(e) => chooseProvider(e.target.value)}>
                {AI_PROVIDERS.map((p) => (
                  <option key={p.key} value={p.key}>
                    {p.label}
                  </option>
                ))}
                <option value={OTHER_PROVIDER}>Autre service compatible OpenAI</option>
              </Select>
            )}
          </Field>

          <Field
            label="Adresse du service"
            required={form.api_format === "openai"}
            hint={
              preset?.local
                ? "Modèle sur le serveur de l’ERP : gardez cette adresse. Sur un autre poste : http://adresse-du-poste:port/v1"
                : form.api_format === "anthropic"
                  ? "À laisser vide, sauf passage par un relais."
                  : undefined
            }
          >
            {({ id, describedBy }) => (
              <Input
                id={id}
                aria-describedby={describedBy}
                value={form.base_url}
                placeholder={form.api_format === "openai" ? "https://…/v1" : ""}
                onChange={(e) => set({ base_url: e.target.value })}
              />
            )}
          </Field>

          <Field
            label="Clé d’API"
            required={form.api_format === "anthropic"}
            hint={
              preset?.local
                ? "Inutile pour un modèle local, sauf si vous en avez défini une."
                : "Fournie par le service. Masquée une fois enregistrée."
            }
          >
            {({ id, describedBy }) => (
              <Input
                id={id}
                type="password"
                autoComplete="new-password"
                aria-describedby={describedBy}
                value={form.api_key}
                onChange={(e) => set({ api_key: e.target.value })}
              />
            )}
          </Field>

          <Field
            label="Modèle"
            required
            hint={
              models.length > 0
                ? `${models.length} modèle${models.length > 1 ? "s" : ""} disponible${models.length > 1 ? "s" : ""} : choisissez dans la liste.`
                : "Cliquez sur « Tester » pour obtenir la liste. Pour lire des photos, prenez un modèle qui lit les images."
            }
          >
            {({ id, describedBy }) => (
              <>
                <Input
                  id={id}
                  list={`${id}-models`}
                  autoComplete="off"
                  aria-describedby={describedBy}
                  value={form.model}
                  onChange={(e) => set({ model: e.target.value })}
                />
                <datalist id={`${id}-models`}>
                  {models.map((model) => (
                    <option key={model} value={model} />
                  ))}
                </datalist>
              </>
            )}
          </Field>

          <Field
            label="Délai maximal (secondes)"
            hint="De 30 à 270. Augmentez-le pour un modèle local lent."
          >
            {({ id, describedBy }) => (
              <Input
                id={id}
                type="number"
                min={30}
                max={270}
                required
                aria-describedby={describedBy}
                value={form.timeout_seconds || ""}
                onChange={(e) => set({ timeout_seconds: Number(e.target.value) })}
              />
            )}
          </Field>
        </fieldset>

        {preset?.local && (
          <p className="text-small text-muted">
            Réglez le modèle local sur au moins 16 000 jetons de contexte : en dessous, le
            catalogue envoyé est coupé et des produits sont oubliés.
          </p>
        )}

        {message && <Notice tone={message.tone}>{message.text}</Notice>}

        {canEdit && (
          <div className="flex flex-wrap justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              loading={test.isPending}
              disabled={busy}
              onClick={onTest}
            >
              {!test.isPending && <PlugZap className="h-4 w-4" aria-hidden="true" />}
              {test.isPending ? "Essai en cours…" : "Tester"}
            </Button>
            <Button type="submit" loading={save.isPending} disabled={busy}>
              {!save.isPending && <Save className="h-4 w-4" aria-hidden="true" />}
              Enregistrer
            </Button>
          </div>
        )}
      </form>
    </Card>
  );
}
