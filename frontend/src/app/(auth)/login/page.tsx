/**
 * Page de connexion — un entrepôt dans le noir, dont on allume la lampe en
 * tirant le cordon pour faire apparaître le formulaire.
 *
 * La lampe n'est éteinte qu'à la première visite sur un appareil : ensuite elle
 * est déjà allumée, pour ne pas ajouter un geste à chaque connexion.
 */
"use client";

import { useCallback, useEffect, useLayoutEffect, useState } from "react";
import { flushSync } from "react-dom";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";

import { PullLamp } from "@/components/auth/pull-lamp";
import styles from "@/components/auth/login-scene.module.css";
import { WarehouseGoods } from "@/components/auth/warehouse-goods";
import { useLogin } from "@/hooks/useAuth";
import { useLoginBranding, useSetupStatus } from "@/hooks/useSetup";

const loginSchema = z.object({
  email: z
    .string()
    .email("Saisissez une adresse complète, par exemple nom@entreprise.ci"),
  password: z.string().min(1, "Saisissez votre mot de passe"),
  company_code: z.string().trim().optional(),
  remember: z.boolean(),
});

type LoginForm = z.infer<typeof loginSchema>;

/** Présent dès que la lampe a été allumée une fois sur cet appareil. */
const LAMP_SEEN_KEY = "erp-login-lamp";

/** Allume avant le premier affichage, sans attendre React : pas d'éclair noir. */
const LIGHT_EARLY = `(function(s){try{if(localStorage.getItem("${LAMP_SEEN_KEY}")||matchMedia("(prefers-reduced-motion: reduce)").matches)s.classList.add("${styles.lit}")}catch(e){}})(document.currentScript.parentElement)`;

function startsLit(): boolean {
  try {
    return (
      localStorage.getItem(LAMP_SEEN_KEY) !== null ||
      matchMedia("(prefers-reduced-motion: reduce)").matches
    );
  } catch {
    return false;
  }
}

/** Sur écran tactile, placer le curseur ouvrirait le clavier sans prévenir. */
const hasKeyboard = () => matchMedia("(hover: hover)").matches;

const useIsomorphicLayoutEffect =
  typeof window === "undefined" ? useEffect : useLayoutEffect;

function refusalMessage(err: unknown): string {
  const response = (err as { response?: { data?: { detail?: unknown } } })?.response;
  const detail = response?.data?.detail;
  // Le backend a répondu (401/400…) : on affiche son message.
  if (typeof detail === "string" && detail.trim()) return detail;
  if (response) return "Identifiants incorrects ou serveur injoignable";
  // Aucune réponse : le backend est arrêté ou l'URL de l'API est fausse. On
  // affiche l'URL réellement configurée (injectée au build) plutôt qu'un port
  // codé en dur, pour ne pas envoyer sur une fausse piste.
  const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8001/api/v1";
  return (
    "Serveur injoignable. Vérifiez que le backend est démarré sur " +
    `${apiUrl} (voir frontend/.env.local).`
  );
}

export default function LoginPage() {
  const router = useRouter();
  const [lit, setLit] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [showCode, setShowCode] = useState(false);
  const [capsLock, setCapsLock] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [shakes, setShakes] = useState(0);

  // Premier lancement (base vierge) → wizard de configuration initiale
  const { data: setupStatus } = useSetupStatus();
  useEffect(() => {
    if (setupStatus?.relay === "pair" || setupStatus?.relay === "receiving") {
      router.replace("/setup/relais");
    } else if (setupStatus?.needs_admin) router.replace("/setup");
  }, [setupStatus, router]);

  const { data: branding } = useLoginBranding();
  const loginMutation = useLogin();
  const opened = loginMutation.isSuccess;

  const {
    register,
    handleSubmit,
    resetField,
    setFocus,
    getValues,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "", company_code: "", remember: false },
  });
  const pending = isSubmitting || loginMutation.isPending;

  const focusForm = useCallback(() => {
    if (hasKeyboard()) setFocus(getValues("email") ? "password" : "email");
  }, [getValues, setFocus]);

  const toggleLamp = useCallback(() => {
    // Synchrone : le formulaire doit être visible pour recevoir le curseur.
    flushSync(() => setLit((value) => !value));
    try {
      localStorage.setItem(LAMP_SEEN_KEY, "1");
    } catch {
      // Stockage refusé : la lampe sera simplement éteinte la prochaine fois.
    }
  }, []);

  useIsomorphicLayoutEffect(() => {
    if (startsLit()) setLit(true);
  }, []);

  useEffect(() => {
    if (startsLit()) focusForm();
  }, [focusForm]);

  // Lampe éteinte, taper directement son adresse allume et remplit le champ.
  useEffect(() => {
    if (lit) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      if (event.key === "Enter") {
        event.preventDefault();
        toggleLamp();
        focusForm();
      } else if (event.key.length === 1 && event.key !== " ") {
        // Le curseur est posé avant la frappe : la lettre arrive dans le champ.
        toggleLamp();
        setFocus("email");
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [lit, toggleLamp, focusForm, setFocus]);

  const onSubmit = async ({ remember, ...credentials }: LoginForm) => {
    try {
      setError(null);
      await loginMutation.mutateAsync({ credentials, remember });
    } catch (err) {
      setError(refusalMessage(err));
      setShakes((count) => count + 1);
      resetField("password");
      setFocus("password");
    }
  };

  // Dans l'ordre de l'écran : le premier champ en erreur reçoit le curseur.
  const emailField = register("email");
  const passwordField = register("password");

  return (
    <div
      className={`${styles.scene} ${lit ? styles.lit : ""}`}
      // La classe peut déjà avoir été posée par le script ci-dessous.
      suppressHydrationWarning
    >
      <script dangerouslySetInnerHTML={{ __html: LIGHT_EARLY }} />

      <div className={styles.room} aria-hidden="true">
        <div className={styles.floor} />
        <WarehouseGoods className={styles.goods} />
      </div>

      <header className={styles.brand}>
        {branding?.logo ? (
          // Logo enregistré en base (data URL) : rien à optimiser par Next.
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={branding.logo}
            alt={branding.name ?? "Logo de l'entreprise"}
            className={styles.logo}
          />
        ) : (
          <p className={styles.brandName}>{branding?.name}</p>
        )}
      </header>

      <PullLamp
        lit={lit}
        onToggle={toggleLamp}
        onRelease={focusForm}
        shakes={shakes}
      />
      <p className={styles.hint} aria-hidden="true">
        Tirez le cordon
        <br />
        pour vous connecter
      </p>

      <main className={styles.main}>
        <section className={styles.panel} aria-labelledby="login-title">
          <div aria-live="polite">
            <h1 id="login-title" className={styles.title}>
              {opened ? "C'est ouvert" : "Bon retour"}
            </h1>
            {(opened || branding?.slogan) && (
              <p className={styles.slogan}>
                {opened ? "Chargement de votre espace…" : branding?.slogan}
              </p>
            )}
          </div>

          {!opened && (
            <>
              <form
                onSubmit={handleSubmit(onSubmit)}
                className={styles.form}
                noValidate
              >
                {error && (
                  <div role="alert" className={styles.refusal}>
                    {error}
                  </div>
                )}

                <div>
                  <label htmlFor="login-email" className={styles.label}>
                    Adresse e-mail
                  </label>
                  <input
                    id="login-email"
                    type="email"
                    autoComplete="username"
                    className={styles.input}
                    aria-invalid={Boolean(errors.email)}
                    aria-describedby="login-email-error"
                    {...emailField}
                  />
                  {errors.email && (
                    <p id="login-email-error" className={styles.error}>
                      {errors.email.message}
                    </p>
                  )}
                </div>

                <div>
                  <label htmlFor="login-password" className={styles.label}>
                    Mot de passe
                  </label>
                  <div className={styles.field}>
                    <input
                      id="login-password"
                      type={showPassword ? "text" : "password"}
                      autoComplete="current-password"
                      className={`${styles.input} ${styles.password}`}
                      aria-invalid={Boolean(errors.password)}
                      aria-describedby="login-password-error login-caps"
                      onKeyUp={(event) =>
                        setCapsLock(event.getModifierState("CapsLock"))
                      }
                      {...passwordField}
                      onBlur={(event) => {
                        setCapsLock(false);
                        void passwordField.onBlur(event);
                      }}
                    />
                    <button
                      type="button"
                      className={styles.reveal}
                      aria-controls="login-password"
                      aria-label={
                        showPassword
                          ? "Masquer le mot de passe"
                          : "Afficher le mot de passe"
                      }
                      onClick={() => setShowPassword((value) => !value)}
                    >
                      {showPassword ? "Masquer" : "Afficher"}
                    </button>
                  </div>
                  {capsLock && (
                    <p id="login-caps" className={styles.note}>
                      Verrouillage des majuscules activé
                    </p>
                  )}
                  {errors.password && (
                    <p id="login-password-error" className={styles.error}>
                      {errors.password.message}
                    </p>
                  )}
                </div>

                {showCode && (
                  <div>
                    <label htmlFor="login-code" className={styles.label}>
                      Code entreprise
                    </label>
                    <input
                      id="login-code"
                      type="text"
                      autoComplete="off"
                      // Le champ apparaît à la demande : on y va directement.
                      autoFocus
                      className={styles.input}
                      {...register("company_code")}
                    />
                  </div>
                )}

                <div className={styles.options}>
                  <label className={styles.remember}>
                    <input type="checkbox" {...register("remember")} />
                    Rester connecté
                  </label>
                  {!showCode && (
                    <button
                      type="button"
                      className={styles.link}
                      onClick={() => setShowCode(true)}
                    >
                      J&apos;ai un code entreprise
                    </button>
                  )}
                </div>

                <button type="submit" disabled={pending} className={styles.submit}>
                  {pending ? "Connexion…" : "Se connecter"}
                </button>
              </form>

              <p className={styles.help}>
                Mot de passe oublié ou pas encore de compte ? L&apos;administrateur
                de votre entreprise peut vous aider.
              </p>
            </>
          )}
        </section>
      </main>
    </div>
  );
}
