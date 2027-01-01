/**
 * Tableau de bord de l'affichage « Atelier ».
 *
 * Une phrase résume ce qui attend, un grand chiffre domine, une seule tuile est
 * colorée (l'argent à récupérer). Les tuiles de détail sont celles des autres
 * affichages : mêmes données, mêmes permissions, aucune valeur fictive.
 */
"use client";

import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowDownRight, ArrowUpRight, Plus, RefreshCw } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
} from "recharts";

import { ConsolidatedRevenue } from "@/components/dashboard/ConsolidatedRevenue";
import { PlannedDeliveries } from "@/components/dashboard/PlannedDeliveries";
import { QuickAccessBar } from "@/components/dashboard/QuickAccessBar";
import { RecentOrders } from "@/components/dashboard/RecentOrders";
import { SalesChannels } from "@/components/dashboard/SalesChannels";
import { TodayAlerts } from "@/components/dashboard/TodayAlerts";
import { WebRequestsTile } from "@/components/dashboard/WebRequestsTile";
import { ChartFigure } from "@/components/shared/chart-figure";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useCurrentUser, usePermission } from "@/hooks/useAuth";
import {
  useReportingKpis,
  useSalesTrend,
  type SalesTrendPoint,
} from "@/hooks/useReporting";
import { useOpenWebRequests } from "@/hooks/useWebRequests";
import { daySummary, monthDelta, monthName, sparkPath } from "@/lib/atelier";
import { cn, formatCurrency, formatNumber } from "@/lib/utils";

const TOOLTIP = {
  contentStyle: {
    borderRadius: 8,
    border: "1px solid hsl(var(--line))",
    background: "hsl(var(--surface))",
    fontSize: 12,
  },
  labelStyle: { color: "hsl(var(--muted))" },
  itemStyle: { color: "hsl(var(--ink))" },
};
const AXIS = { fontSize: 12, fill: "hsl(var(--faint))" };

/** Grand chiffre : encaissements, et leur évolution face au facturé. */
function CollectedCard({ total, trend }: { total: number; trend: SalesTrendPoint[] }) {
  const can = usePermission();
  const delta = monthDelta(trend.map((point) => point.collected));
  const [before, last] = trend.slice(-3, -1);
  const DeltaIcon = (delta ?? 0) < 0 ? ArrowDownRight : ArrowUpRight;

  return (
    <Card className="flex flex-col overflow-hidden">
      <h2 className="text-title font-medium text-ink">Encaissements</h2>
      <p className="mt-2 text-[32px] font-semibold leading-10 tracking-tight tabular-nums text-ink sm:text-[40px] sm:leading-[48px]">
        {formatNumber(total)}{" "}
        <span className="text-title font-medium tracking-normal text-muted">FCFA</span>
      </p>
      <p className="mt-2 flex flex-wrap items-center gap-2 text-small text-muted">
        {delta !== null && (
          <span
            className={cn(
              "inline-flex items-center gap-1 font-semibold",
              delta < 0 ? "text-danger" : "text-success",
            )}
          >
            <DeltaIcon className="h-4 w-4" aria-hidden="true" />
            {delta > 0 ? "+" : ""}
            {formatNumber(delta)} %
          </span>
        )}
        {delta === null
          ? "Règlements reçus au total"
          : `en ${monthName(last.month, "long")}, par rapport à ${monthName(before.month, "long")}`}
      </p>

      <ChartFigure
        className="-mx-6 mt-4 h-40"
        label="Encaissé et facturé par mois"
        values={trend.map((point) => ({
          name: monthName(point.month, "long"),
          value: `${formatCurrency(point.collected)} encaissés, ${formatCurrency(point.invoiced)} facturés`,
        }))}
      >
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart
            accessibilityLayer={false}
            data={trend}
            margin={{ top: 8, right: 0, bottom: 0, left: 0 }}
          >
            <defs>
              <linearGradient id="atelier-area" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="hsl(var(--chart))" stopOpacity={0.35} />
                <stop offset="100%" stopColor="hsl(var(--chart))" stopOpacity={0} />
              </linearGradient>
            </defs>
            <XAxis dataKey="month" hide />
            <Tooltip
              formatter={(value: number) => formatCurrency(value)}
              labelFormatter={(month: string) => monthName(month, "long")}
              {...TOOLTIP}
            />
            <Area
              dataKey="collected"
              name="Encaissé"
              stroke="hsl(var(--chart))"
              strokeWidth={2}
              fill="url(#atelier-area)"
              isAnimationActive={false}
            />
            <Area
              dataKey="invoiced"
              name="Facturé"
              stroke="hsl(var(--faint))"
              strokeWidth={1.5}
              strokeDasharray="4 4"
              fill="none"
              isAnimationActive={false}
            />
          </AreaChart>
        </ResponsiveContainer>
      </ChartFigure>
      <div className="mt-2 flex gap-4 text-small text-muted" aria-hidden="true">
        <span className="flex items-center gap-2">
          <span className="h-0.5 w-4 bg-[hsl(var(--chart))]" />
          Encaissé
        </span>
        <span className="flex items-center gap-2">
          <span className="w-4 border-t-2 border-dashed border-faint" />
          Facturé
        </span>
      </div>

      <div className="mt-auto flex flex-wrap gap-2 pt-4">
        {can("quote:create") && (
          <Link
            href="/dashboard/sales/quotes/new"
            className={cn(buttonVariants(), "flex-1")}
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Nouveau devis
          </Link>
        )}
        {can("invoice:view") && (
          <Link
            href="/dashboard/invoicing"
            className={cn(buttonVariants({ variant: "outline" }), "flex-1")}
          >
            Voir les factures
          </Link>
        )}
      </div>
    </Card>
  );
}

/** Indicateur compact, avec mini-courbe des douze derniers mois si elle existe. */
function Tile({
  label,
  value,
  unit,
  hint,
  series,
  className,
}: {
  label: string;
  value: string;
  unit?: string;
  hint: string;
  series?: number[];
  className?: string;
}) {
  const path = sparkPath(series ?? [], 72, 24);
  return (
    <div className={cn("flex min-h-[152px] flex-col rounded-control bg-subtle p-4", className)}>
      <p className="text-body text-muted">{label}</p>
      <p className="mt-1 flex flex-wrap items-baseline gap-x-1 text-heading font-semibold tabular-nums text-ink">
        {value}
        {unit && <span className="text-small font-medium text-muted">{unit}</span>}
      </p>
      <div className="mt-auto flex items-end justify-between gap-2 pt-2">
        <p className="text-small text-muted">{hint}</p>
        {path && (
          <svg
            viewBox="-2 -2 76 28"
            className="h-7 w-[76px] shrink-0 text-ink"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.75"
            strokeLinejoin="round"
            strokeLinecap="round"
            aria-hidden="true"
          >
            <path d={path} />
          </svg>
        )}
      </div>
    </div>
  );
}

/** Entrées au-dessus de la ligne, dépenses en dessous, sur six mois. */
function CashFlowCard({ trend }: { trend: SalesTrendPoint[] }) {
  const months = trend.slice(-6);
  const data = months.map((point) => ({
    month: point.month,
    in: point.collected,
    out: -point.expenses,
  }));

  return (
    <Card className="flex flex-col">
      <h2 className="text-title font-medium text-ink">Entrées et dépenses</h2>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-small text-muted" aria-hidden="true">
        <span className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-[hsl(var(--chart))]" />
          Encaissé
        </span>
        <span className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-[hsl(var(--chart-out))]" />
          Dépensé
        </span>
      </div>
      <div className="mt-4 flex flex-1 flex-col justify-center rounded-control bg-subtle p-2">
        <ChartFigure
          className="h-64"
          label="Encaissements et dépenses par mois"
          values={months.map((point) => ({
            name: monthName(point.month, "long"),
            value: `${formatCurrency(point.collected)} encaissés, ${formatCurrency(point.expenses)} dépensés`,
          }))}
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              accessibilityLayer={false}
              data={data}
              stackOffset="sign"
              margin={{ top: 8, right: 0, bottom: 0, left: 0 }}
            >
              <XAxis
                dataKey="month"
                tick={AXIS}
                axisLine={false}
                tickLine={false}
                interval={0}
                tickFormatter={(month: string) => monthName(month)}
              />
              <Tooltip
                formatter={(value: number) => formatCurrency(Math.abs(value))}
                labelFormatter={(month: string) => monthName(month, "long")}
                cursor={{ fill: "hsl(var(--line))", opacity: 0.5 }}
                {...TOOLTIP}
              />
              <ReferenceLine y={0} stroke="hsl(var(--ghost))" />
              <Bar
                dataKey="in"
                name="Encaissé"
                stackId="flux"
                fill="hsl(var(--chart))"
                radius={[4, 4, 0, 0]}
                maxBarSize={24}
                isAnimationActive={false}
              />
              <Bar
                dataKey="out"
                name="Dépensé"
                stackId="flux"
                fill="hsl(var(--chart-out))"
                radius={[4, 4, 0, 0]}
                maxBarSize={24}
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </ChartFigure>
      </div>
    </Card>
  );
}

export function AtelierDashboard({ firstName }: { firstName: string }) {
  const queryClient = useQueryClient();
  const can = usePermission();
  const { data: user } = useCurrentUser();
  const canQuotes = can("quote:view");
  const { data: kpis, isLoading } = useReportingKpis();
  const { data: trend = [] } = useSalesTrend(12);
  const requests = useOpenWebRequests(8, Boolean(user) && canQuotes);

  // Tant que tout n'est pas chargé, ne pas annoncer « tout est à jour ».
  const ready = kpis && (!canQuotes || requests.data);
  const summary = ready
    ? daySummary({
        requests: requests.data?.total ?? 0,
        openInvoices: kpis.outstanding_count ?? 0,
        draftOrders: kpis.orders_draft ?? 0,
      })
    : "Voici ce qui se passe dans votre entreprise aujourd'hui.";

  return (
    <div className="space-y-6 pb-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-page font-semibold tracking-tight text-ink">
            {firstName ? `Bonjour, ${firstName}` : "Bonjour"}
          </h1>
          <p className="mt-2 text-title text-muted">{summary}</p>
        </div>
        <Button
          variant="outline"
          onClick={() => queryClient.invalidateQueries()}
          title="Recharger les indicateurs"
        >
          <RefreshCw className="h-4 w-4" />
          Actualiser
        </Button>
      </div>

      {isLoading ? (
        <div className="grid gap-6 lg:grid-cols-2 xl:grid-cols-12">
          {["xl:col-span-5", "xl:col-span-4", "lg:col-span-2 xl:col-span-3"].map((span) => (
            <div key={span} className={cn("h-96 animate-pulse rounded-card bg-surface", span)} />
          ))}
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2 xl:grid-cols-12 [&>*]:min-w-0">
          <div className="grid xl:col-span-5">
            <CollectedCard total={kpis?.total_collected ?? 0} trend={trend} />
          </div>
          <Card className="grid grid-cols-1 gap-2 p-2 min-[420px]:grid-cols-2 xl:col-span-4">
            <Tile
              label="Reste à recouvrer"
              value={formatNumber(kpis?.outstanding ?? 0)}
              unit="FCFA"
              hint={`${formatNumber(kpis?.outstanding_count ?? 0)} facture(s) ouverte(s)`}
              className="atelier-highlight"
            />
            <Tile
              label="Facturé"
              value={formatNumber(kpis?.total_invoiced ?? 0)}
              unit="FCFA"
              hint="au total"
              series={trend.map((point) => point.invoiced)}
            />
            <Tile
              label="Dépenses"
              value={formatNumber(kpis?.total_expenses ?? 0)}
              unit="FCFA"
              hint="au total"
              series={trend.map((point) => point.expenses)}
            />
            <Tile
              label="Commandes"
              value={formatNumber(kpis?.orders_total ?? 0)}
              hint={`${formatNumber(kpis?.orders_confirmed ?? 0)} confirmée(s), ${formatNumber(kpis?.orders_draft ?? 0)} en brouillon`}
            />
          </Card>
          <div className="grid lg:col-span-2 xl:col-span-3">
            <CashFlowCard trend={trend} />
          </div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3 [&>*]:min-w-0">
        <div className="lg:col-span-2">
          <RecentOrders />
        </div>
        <TodayAlerts />
      </div>

      <div
        className={cn(
          "grid items-start gap-6 md:grid-cols-2 [&>*]:min-w-0",
          canQuotes && "xl:grid-cols-3",
        )}
      >
        <SalesChannels />
        <PlannedDeliveries />
        {canQuotes && <WebRequestsTile />}
      </div>

      {/* Consolidation multi-établissements (D-04) — profils de portée groupe. */}
      <ConsolidatedRevenue />
      <QuickAccessBar />
    </div>
  );
}
