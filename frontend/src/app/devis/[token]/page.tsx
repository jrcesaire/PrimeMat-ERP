/** Devis ouvert par le client depuis son lien, sans compte. */
import type { Metadata } from "next";

import { PublicQuote } from "./public-quote";

export const metadata: Metadata = {
  title: "Votre devis",
  description: "Consultez et validez votre devis en ligne.",
  // L'adresse vaut clé d'accès : ni moteur de recherche, ni site tiers.
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

export default async function PublicQuotePage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  return <PublicQuote token={(await params).token} />;
}
