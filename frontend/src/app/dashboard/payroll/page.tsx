/**
 * Hub du module Paie — conformité, échéances et accès aux sous-écrans.
 */
"use client";

import { AlertTriangle, OctagonAlert } from "lucide-react";
import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { usePayrollCompliance } from "@/hooks/usePayroll";
import { cn, formatDate } from "@/lib/utils";

const LINKS = [
  {
    href: "/dashboard/payroll/employees",
    title: "Employés & contrats",
    desc: "Registre du personnel, salaires de base et paramètres de paie.",
  },
  {
    href: "/dashboard/payroll/runs",
    title: "Périodes & lots",
    desc: "Créer une période, générer le lot mensuel, le valider et le payer.",
  },
  {
    href: "/dashboard/payroll/payslips",
    title: "Bulletins de paie",
    desc: "Calculer, compléter, valider et imprimer les bulletins.",
  },
  {
    href: "/dashboard/payroll/declarations",
    title: "Déclarations sociales & fiscales",
    desc: "CNPS, ITS, CMU, FDFP et déclaration DGI par période.",
  },
  {
    href: "/dashboard/payroll/settings",
    title: "Paramètres de paie",
    desc: "SMIG, taux CNPS, plafond, RICF et barème ITS.",
  },
];

export default function PayrollHubPage() {
  const { data: compliance } = usePayrollCompliance();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Paie"
        subtitle="Gestion du personnel, des bulletins et des déclarations sociales et fiscales."
      />

      {compliance && (
        <Card className="p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-body font-semibold text-ink">Conformité paie</h2>
              <p className="mt-1 text-small text-muted">
                {compliance.employee_count} salarié(s) actif(s) —{" "}
                {compliance.open_payslips} bulletin(s) à traiter.
              </p>
            </div>
            <Link
              href="/dashboard/payroll/declarations"
              className={buttonVariants({ variant: "outline", size: "sm" })}
            >
              Voir les déclarations
            </Link>
          </div>

          {compliance.alerts.length > 0 ? (
            <ul className="mt-4 space-y-2">
              {compliance.alerts.map((alert) => {
                const blocking = alert.level === "error";
                const Icon = blocking ? OctagonAlert : AlertTriangle;
                return (
                  <li
                    key={alert.code}
                    className={cn(
                      "flex items-start gap-2 rounded-control p-3 text-body",
                      blocking
                        ? "bg-danger-soft text-danger"
                        : "bg-warning-soft text-warning",
                    )}
                  >
                    <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>
                      <span className="font-semibold">
                        {blocking ? "Bloquant" : "À vérifier"} :
                      </span>{" "}
                      {alert.message}
                    </span>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="mt-3 text-small text-muted">
              Aucune alerte de conformité détectée.
            </p>
          )}

          <dl className="mt-4 flex flex-wrap gap-3">
            {compliance.deadlines.map((deadline) => (
              <div key={deadline.code} className="rounded-control bg-subtle px-3 py-2">
                <dt className="text-small text-muted">{deadline.label}</dt>
                <dd className="text-body font-semibold text-ink">
                  Avant le {formatDate(deadline.due_date)}
                </dd>
              </div>
            ))}
          </dl>
        </Card>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {LINKS.map((link) => (
          <Link key={link.href} href={link.href} className="block rounded-card">
            <Card className="h-full p-5 transition-colors hover:border-primary/40">
              <h2 className="text-body font-semibold text-ink">{link.title}</h2>
              <p className="mt-1 text-body text-muted">{link.desc}</p>
            </Card>
          </Link>
        ))}
      </div>
    </div>
  );
}
