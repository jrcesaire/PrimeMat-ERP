/**
 * Hub du module Paie — accès aux sous-écrans.
 */
"use client";

import Link from "next/link";
import { Card } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { usePayrollCompliance } from "@/hooks/usePayroll";

const LINKS = [
  {
    href: "/dashboard/payroll/employees",
    title: "Employés & contrats",
    desc: "Registre du personnel, salaires de base et paramètres de paie.",
  },
  {
    href: "/dashboard/payroll/payslips",
    title: "Bulletins de paie",
    desc: "Calculer, valider, imprimer et payer les bulletins.",
  },
  {
    href: "/dashboard/payroll/runs",
    title: "Périodes & lots",
    desc: "Créer une période et générer le lot mensuel de bulletins.",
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
              <h3 className="text-body font-semibold text-ink">Conformité paie</h3>
              <p className="mt-1 text-small text-muted">
                {compliance.employee_count} salarié(s) actif(s) —{" "}
                {compliance.open_payslips} bulletin(s) à traiter.
              </p>
            </div>
            <Link
              href="/dashboard/payroll/declarations"
              className="text-small text-muted underline-offset-2 hover:text-ink hover:underline"
            >
              Voir les déclarations
            </Link>
          </div>

          {compliance.alerts.length > 0 && (
            <ul className="mt-4 space-y-2">
              {compliance.alerts.map((alert) => (
                <li key={alert.code} className="rounded-control bg-subtle p-3 text-body">
                  <span className="font-semibold">
                    {alert.level === "error" ? "Bloquant" : "À vérifier"} :
                  </span>{" "}
                  {alert.message}
                </li>
              ))}
            </ul>
          )}
          {compliance.alerts.length === 0 && (
            <p className="mt-3 text-small text-muted">
              Aucune alerte de conformité détectée.
            </p>
          )}

          <div className="mt-4 flex flex-wrap gap-3">
            {compliance.deadlines.map((deadline) => (
              <div key={deadline.code} className="rounded-control bg-subtle px-3 py-2">
                <p className="text-small text-muted">{deadline.label}</p>
                <p className="text-body font-semibold">{deadline.due_date}</p>
              </div>
            ))}
          </div>
        </Card>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {LINKS.map((link) => (
          <Link key={link.href} href={link.href} className="block">
            <Card className="h-full p-5 transition hover:shadow-md">
              <h3 className="text-body font-semibold text-ink">
                {link.title}
              </h3>
              <p className="mt-1 text-body text-muted">{link.desc}</p>
            </Card>
          </Link>
        ))}
      </div>
    </div>
  );
}
