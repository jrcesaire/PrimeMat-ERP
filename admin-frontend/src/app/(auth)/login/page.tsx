/**
 * Connexion à la console.
 *
 * Le formulaire est celui de l'ERP (e-mail, mot de passe, code entreprise
 * facultatif) : mêmes comptes, même API. Ce qui change, c'est la destination —
 * la console n'ouvre jamais l'ERP et inversement.
 *
 * Après succès : choix d'établissement s'il y en a plusieurs, sinon l'accueil.
 */
"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ChevronDown, LogIn } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useLogin } from "@/hooks/useAuth";
import { handleApiError } from "@/lib/api/client";
import { isAuthenticated } from "@/lib/auth/auth";
import { CONSOLE_HOME } from "@/lib/nav";

export default function LoginPage() {
  const router = useRouter();
  const login = useLogin();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [companyCode, setCompanyCode] = useState("");
  const [showCompanyCode, setShowCompanyCode] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Déjà connecté : on ne redemande pas les identifiants.
  useEffect(() => {
    if (isAuthenticated()) router.replace(CONSOLE_HOME);
  }, [router]);

  const onSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    login.mutate(
      {
        email: email.trim(),
        password,
        ...(companyCode.trim() ? { company_code: companyCode.trim() } : {}),
      },
      {
        onError: (err) => {
          const parsed = handleApiError(err);
          setError(
            parsed.status === 401
              ? "Identifiants incorrects ou compte suspendu."
              : parsed.message,
          );
        },
      },
    );
  };

  return (
    <Card className="p-6">
      <h1 className="text-heading font-semibold text-ink">Connexion</h1>
      <p className="mt-1 text-body text-muted">
        Utilisez votre compte PrimeMat. Seuls les comptes habilités entrent ici.
      </p>

      <form className="mt-6 flex flex-col gap-4" onSubmit={onSubmit} noValidate>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="email">Adresse e-mail</Label>
          <Input
            id="email"
            name="email"
            type="email"
            inputMode="email"
            autoComplete="username"
            spellCheck={false}
            required
            autoFocus
            placeholder="nom@entreprise.ci"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            invalid={Boolean(error)}
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="password">Mot de passe</Label>
          <Input
            id="password"
            name="password"
            type="password"
            autoComplete="current-password"
            required
            placeholder="••••••••"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            invalid={Boolean(error)}
          />
        </div>

        <div>
          <button
            type="button"
            className="flex items-center gap-1 rounded-control text-small font-medium text-muted hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
            aria-expanded={showCompanyCode}
            aria-controls="company-code"
            onClick={() => setShowCompanyCode((value) => !value)}
          >
            <ChevronDown
              className={`h-4 w-4 transition-transform ${showCompanyCode ? "rotate-180" : ""}`}
              aria-hidden="true"
            />
            Code entreprise (si vous en avez plusieurs)
          </button>
          {showCompanyCode && (
            <div className="mt-2 flex flex-col gap-1.5" id="company-code">
              <Label htmlFor="company-code-input">Code entreprise</Label>
              <Input
                id="company-code-input"
                name="company_code"
                autoComplete="off"
                spellCheck={false}
                placeholder="ABC"
                value={companyCode}
                onChange={(event) => setCompanyCode(event.target.value)}
              />
            </div>
          )}
        </div>

        <div aria-live="polite" className="min-h-[20px]">
          {error && <p className="text-body text-danger">{error}</p>}
        </div>

        <Button type="submit" loading={login.isPending} className="w-full">
          {!login.isPending && <LogIn className="h-4 w-4" aria-hidden="true" />}
          Se connecter
        </Button>
      </form>
    </Card>
  );
}
