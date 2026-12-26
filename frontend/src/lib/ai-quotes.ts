/**
 * Assistant IA — types et fonctions pures (testées dans `ai-quotes.test.ts`).
 */
import { formatNumber } from "@/lib/utils";

export interface AiStatus {
  configured: boolean;
  /** Machine qui reçoit les demandes, et si elle est sur place. */
  host: string;
  local: boolean;
  max_upload_mb: number;
}

export interface AiCut {
  quantity: number;
  length: number;
}

export interface AiQuoteLine {
  id: number;
  raw_text: string;
  product_id: number | null;
  product_name: string | null;
  reference: string | null;
  variant_label: string | null;
  by_length: boolean;
  unit: string | null;
  quantity: number | null;
  cuts: AiCut[];
  discount_percent: number;
  /** La ligne figure dans le devis. */
  ready: boolean;
  issue: string | null;
  suggestions: { product_id: number; name: string; reference: string }[];
  unit_price: number | null;
  subtotal: number | null;
}

export interface AiQuoteRequest {
  id: number;
  source_type: string;
  source_name: string | null;
  client_hint: string | null;
  remarks: string | null;
  partner_id: number | null;
  partner_name: string | null;
  created_at: string;
  can_undo: boolean;
  lines: AiQuoteLine[];
  messages: { role: "user" | "assistant"; text: string }[];
  quote: {
    id: number;
    reference: string;
    status: string;
    currency_code: string;
    amount_untaxed: number;
    tax_amount: number;
    amount_total: number;
  } | null;
}

export interface AiQuoteRequestItem {
  id: number;
  created_at: string;
  source_type: string;
  source_name: string | null;
  partner_name: string | null;
  quote_reference: string | null;
  lines_count: number;
  pending_count: number;
}

export const ACCEPTED_FILES = ".jpg,.jpeg,.png,.webp,.gif,.pdf,.docx,.xlsx,.xlsm,.csv,.txt";

const ACCEPTED_EXTENSIONS = new Set(ACCEPTED_FILES.split(","));

/** Motif de refus d'un fichier avant envoi, ou `null` s'il convient. */
export function fileProblem(file: { name: string; size: number }, maxMb: number): string | null {
  const dot = file.name.lastIndexOf(".");
  const ext = dot < 0 ? "" : file.name.slice(dot).toLowerCase();
  if (!ACCEPTED_EXTENSIONS.has(ext)) {
    return "Format non pris en charge. Utilisez une photo (JPG, PNG, WebP), un PDF, Word (.docx), Excel, CSV ou texte.";
  }
  if (file.size > maxMb * 1024 * 1024) return `Fichier trop volumineux (maximum ${maxMb} Mo).`;
  return null;
}

/** « 20 × 6 m + 5 × 4,5 m ». */
export function cutsLabel(cuts: AiCut[]): string {
  return cuts.map((c) => `${formatNumber(c.quantity)} × ${formatNumber(c.length, 2)} m`).join(" + ");
}

/** Lit « 20x6 + 5 x 4,5 » ; `null` si la saisie est incomplète. */
export function parseCuts(text: string): AiCut[] | null {
  const parts = text.split(/[+;]/).map((p) => p.trim()).filter(Boolean);
  if (parts.length === 0) return null;
  const cuts: AiCut[] = [];
  for (const part of parts) {
    const match = part.match(/^(\d+)\s*[x×*]\s*(\d+(?:[.,]\d+)?)\s*m?$/i);
    if (!match) return null;
    const cut = { quantity: Number(match[1]), length: Number(match[2].replace(",", ".")) };
    if (cut.quantity < 1 || cut.length <= 0) return null;
    cuts.push(cut);
  }
  return cuts;
}

/** Lit une quantité française (« 1 200,5 ») ; `null` si invalide. */
export function parseQuantity(text: string): number | null {
  const value = Number(text.replace(/\s/g, "").replace(",", "."));
  return text.trim() && Number.isFinite(value) && value > 0 ? value : null;
}
