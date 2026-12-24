/**
 * Page « Lettrage tiers » — rapprochement paiement ↔ facture.
 *
 * Permet de visualiser les factures avec un solde restant à lettrer
 * et de créer des lettrages (allocations) liant un paiement à une facture.
 */
"use client";
import { NumberInput } from "@/components/ui/number-input";

import { useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  Clock,
  CreditCard,
  FileText,
  Loader2,
  Plus,
  Search,
  User,
  Wallet,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiClient } from "@/lib/api/client";
import {
  useAllocationSummary,
  useCreateAllocation,
  useAllocationsForInvoice,
  type InvoiceAllocationSummary,
} from "@/hooks/useAllocations";

interface PaymentLite {
  id: number;
  reference: string;
  amount: number;
  payment_date: string;
  payment_type: string;
  status: string;
}

const EMPTY_SUMMARY: InvoiceAllocationSummary[] = [];

export default function AllocationsPage() {
  const [selectedInvoiceId, setSelectedInvoiceId] = useState<number | null>(
    null
  );
  const [paymentId, setPaymentId] = useState<number | null>(null);
  const [allocatedAmount, setAllocatedAmount] = useState<number | null>(null);
  const [allocationDate, setAllocationDate] = useState<string>(
    new Date().toISOString().split("T")[0]
  );
  const [notes, setNotes] = useState("");

  const summary = useAllocationSummary();
  const data = summary.data ?? EMPTY_SUMMARY;
  const isLoading = summary.isPending;

  const createAllocation = useCreateAllocation();
  const isCreating = createAllocation.isPending;

  // Hooks toujours appelés inconditionnellement (Rules of Hooks) :
  // le hook gère lui-même le cas invoiceId === null via enabled: !!invoiceId.
  const allocationsQuery = useAllocationsForInvoice(selectedInvoiceId);
  const allocations = allocationsQuery.data ?? [];

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedInvoiceId || !paymentId || !allocatedAmount) return;
    try {
      await createAllocation.mutateAsync({
        invoice_id: selectedInvoiceId,
        payment_id: paymentId,
        allocated_amount: allocatedAmount,
        allocation_date: allocationDate,
        notes: notes || undefined,
      });
      setPaymentId(null);
      setAllocatedAmount(null);
      setNotes("");
    } catch {
      // L'erreur est déjà affichée par react-query / API
    }
  };

  const formatAmount = (v: number) => v.toLocaleString("fr-FR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-[400px]">
        <Loader2 className="h-8 w-8 animate-spin text-info" />
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {/* En-tête */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-page font-semibold leading-tight text-ink">
            Lettrage tiers — Factures ↔ Paiements
          </h1>
          <p className="text-muted">
            Rapprochez les paiements encaissés/émis avec les factures
            correspondantes pour solder les comptes tiers (411 / 401).
          </p>
        </div>
        <Button
          className="bg-[#0a2a6b] text-white hover:bg-[#0d3a8f]"
          onClick={() => setSelectedInvoiceId(null)}
        >
          <FileText className="mr-2 h-4 w-4" /> Toutes les factures
        </Button>
      </div>

      <hr className="border-line" />

      {/* Section 1 : Factures avec solde restant */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <CreditCard className="h-4 w-4" />
            Factures en attente de lettrage
          </CardTitle>
          <CardDescription>
            Solde restant = montant total − montants déjà lettrés
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Référence</TableHead>
                  <TableHead>Partenaire</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead className="text-right">Montant total</TableHead>
                  <TableHead className="text-right">Déjà lettré</TableHead>
                  <TableHead className="text-right">Solde restant</TableHead>
                  <TableHead className="text-right">Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.map((inv) => (
                  <TableRow
                    key={inv.invoice_id}
                    className="cursor-pointer hover:bg-subtle"
                    onClick={() =>
                      setSelectedInvoiceId(
                        selectedInvoiceId === inv.invoice_id ? null : inv.invoice_id
                      )
                    }
                  >
                    <TableCell className="font-medium">{inv.invoice_reference}</TableCell>
                    <TableCell className="text-body text-muted">—</TableCell>
                    <TableCell className="text-body text-muted">—</TableCell>
                    <TableCell className="text-right text-body font-medium">
                      {formatAmount(inv.amount_total)}
                    </TableCell>
                    <TableCell className="text-right text-body">
                      {formatAmount(inv.allocated_amount)}
                    </TableCell>
                    <TableCell
                      className={`text-right text-body font-medium ${
                        inv.remaining_amount > 0
                          ? "text-warning"
                          : "text-success"
                      }`}
                    >
                      {formatAmount(inv.remaining_amount)}
                    </TableCell>
                    <TableCell>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={inv.remaining_amount <= 0}
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedInvoiceId(inv.invoice_id);
                        }}
                      >
                        {inv.remaining_amount <= 0 ? "Soldé" : "Lettre"}
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
                {data.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={7} className="text-center text-muted">
                      Aucune facture avec solde restant à lettrer.
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>

      {/* Section 2 : Formulaire de lettrage (si une facture est sélectionnée) */}
      {selectedInvoiceId && (
        <Card className="border-info/35">
          <CardHeader className="flex flex-row items-center justify-between pb-3">
            <CardTitle className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-info" />
              Créer un lettrage
            </CardTitle>
            <CardDescription className="text-body text-muted">
              Facture sélectionnée : #{selectedInvoiceId}
            </CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <div className="space-y-2">
              <Label htmlFor="accounting-allocations-1">ID du paiement</Label>
              <NumberInput id="accounting-allocations-1"
                value={paymentId ?? ""}
                onChange={(v, raw) => setPaymentId(raw === "" ? null : v)}
                placeholder="Ex: 42"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="accounting-allocations-2">Montant à allouer</Label>
              <NumberInput id="accounting-allocations-2"
                value={allocatedAmount ?? ""}
                onChange={(v, raw) => setAllocatedAmount(raw === "" ? null : v)}
                placeholder="0,00"
              />
            </div>
            <div className="space-y-2 flex items-end">
              <Label htmlFor="accounting-allocations-3">Date</Label>
              <Input id="accounting-allocations-3"
                type="date"
                value={allocationDate}
                onChange={(e) => setAllocationDate(e.target.value)}
              />
            </div>
            <div className="space-y-2 md:col-span-3">
              <Label htmlFor="accounting-allocations-4">Notes (optionnel)</Label>
              <Input id="accounting-allocations-4"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Référence chèque, numéro de virement…"
              />
            </div>
          </CardContent>
          <CardFooter>
            <Button
              type="submit"
              onClick={handleCreate}
              disabled={isCreating || !selectedInvoiceId || !paymentId || !allocatedAmount}
              className="bg-[#0a2a6b] text-white w-full hover:bg-[#0d3a8f] flex items-center justify-center gap-2"
            >
              {isCreating ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Enregistrement…
                </>
              ) : (
                <>
                  <Plus className="mr-2 h-4 w-4" />
                  Confirmer le lettrage
                </>
              )}
            </Button>
          </CardFooter>
        </Card>
      )}

      {/* Section 3 : Lettrages existants pour la facture sélectionnée */}
      {selectedInvoiceId && allocations.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Clock className="h-4 w-4" />
              Lettrages existants
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Paiement</TableHead>
                    <TableHead className="text-right">Montant alloué</TableHead>
                    <TableHead>Date</TableHead>
                    <TableHead>Notes</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {allocations.map((alloc) => (
                    <TableRow key={alloc.id}>
                      <TableCell>
                        <div className="flex items-center gap-2">
                          <Wallet className="h-3 w-3 text-faint" />
                          <span className="text-body font-medium">#{alloc.payment_id}</span>
                        </div>
                      </TableCell>
                      <TableCell className="text-right text-body font-medium">
                        {formatAmount(alloc.allocated_amount)}
                      </TableCell>
                      <TableCell className="text-body text-muted">
                        {alloc.allocation_date}
                      </TableCell>
                      <TableCell className="text-body text-muted">
                        {alloc.notes ?? "—"}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
