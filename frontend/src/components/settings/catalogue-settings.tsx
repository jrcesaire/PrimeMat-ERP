/**
 * Paramètres du catalogue — trois onglets sous la section « Catégories » :
 * familles, bibliothèque de propriétés et unités de mesure.
 */
"use client";

import { useState } from "react";
import { Tabs } from "@/components/ui/tabs";
import CategoriesTab from "@/components/settings/categories-tab";
import { PropertiesTab } from "@/components/settings/properties-tab";
import { UnitsTab } from "@/components/settings/units-tab";

type CatalogueTab = "categories" | "properties" | "units";

const TABS = [
  { key: "categories" as const, label: "Catégories" },
  { key: "properties" as const, label: "Propriétés" },
  { key: "units" as const, label: "Unités de mesure" },
];

export function CatalogueSettings() {
  const [tab, setTab] = useState<CatalogueTab>("categories");

  return (
    <div className="space-y-6">
      <Tabs value={tab} onChange={setTab} items={TABS} />
      {tab === "categories" && <CategoriesTab />}
      {tab === "properties" && <PropertiesTab />}
      {tab === "units" && <UnitsTab />}
    </div>
  );
}
