/** Adresses publiques d'un devis et message WhatsApp prérempli. */
import { formatCurrency } from "@/lib/utils";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

/** Page du devis et PDF, en adresses complètes. */
export function publicQuoteUrls(
  share: { base_url: string | null; path: string | null },
  origin: string,
): { page: string; pdf: string } | null {
  if (!share.path) return null;
  const base = share.base_url ?? origin;
  const token = share.path.split("/").pop();
  // En production l'API est servie sous la même adresse (« /api/v1 »).
  const api = new URL(API_URL.replace(/\/$/, ""), base).href;
  return { page: `${base}${share.path}`, pdf: `${api}/public/quotes/${token}/pdf` };
}

/** Lien `wa.me` ; sans numéro, WhatsApp demande la conversation. */
export function whatsappLink({
  phone,
  partner,
  reference,
  amount,
  urls,
}: {
  phone: string | null;
  partner: string | null;
  reference: string;
  amount: number;
  urls: { page: string; pdf: string };
}): string {
  const text = [
    partner ? `Bonjour ${partner},` : "Bonjour,",
    `Voici votre devis ${reference} d'un montant de ${formatCurrency(amount)}.`,
    `Le consulter et le valider en ligne :\n${urls.page}`,
    `Le télécharger en PDF :\n${urls.pdf}`,
  ].join("\n\n");
  return `https://wa.me/${phone?.replace(/\D/g, "") ?? ""}?text=${encodeURIComponent(text)}`;
}
