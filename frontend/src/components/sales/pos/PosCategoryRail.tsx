"use client";

import { useMemo, useState } from "react";
import { LayoutGrid, Search } from "lucide-react";
import { Chip, ChipGroup } from "@/components/ui/chip";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import type { CategoryUsage } from "@/hooks/useCatalogue";
import type { CategoryTreeNode } from "@/lib/types";
import { cn } from "@/lib/utils";

interface Props {
  tree: CategoryTreeNode[];
  usage: CategoryUsage[];
  selectedId: number | null;
  onSelect: (id: number | null) => void;
}

interface FlatNode {
  node: CategoryTreeNode;
  depth: number;
}

function flatten(nodes: CategoryTreeNode[], depth = 0): FlatNode[] {
  const out: FlatNode[] = [];
  for (const node of nodes) {
    out.push({ node, depth });
    if (node.children?.length) out.push(...flatten(node.children, depth + 1));
  }
  return out;
}

/** Nombre de catégories affichées directement (les plus utilisées). */
const TOP_COUNT = 5;

export function PosCategoryRail({ tree, usage, selectedId, onSelect }: Props) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");

  const flat = useMemo(() => flatten(tree), [tree]);
  const counts = useMemo(
    () => new Map(usage.map((item) => [item.category_id, item.count])),
    [usage],
  );

  // Les 5 catégories les plus utilisées (nombre de produits), quel que soit
  // leur niveau ; les catégories sans produit restent accessibles via « Tout ».
  const top = useMemo(() => {
    const used = flat.filter((item) => (counts.get(item.node.id) ?? 0) > 0);
    const pool = used.length > 0 ? used : flat;
    return [...pool]
      .sort(
        (a, b) =>
          (counts.get(b.node.id) ?? 0) - (counts.get(a.node.id) ?? 0) ||
          a.node.name.localeCompare(b.node.name, "fr"),
      )
      .slice(0, TOP_COUNT);
  }, [flat, counts]);

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return flat;
    return flat.filter((item) => item.node.name.toLowerCase().includes(needle));
  }, [flat, query]);

  if (flat.length === 0) return null;

  const choose = (id: number | null) => {
    onSelect(id);
    setOpen(false);
    setQuery("");
  };

  return (
    <>
      <ChipGroup className="flex-nowrap overflow-x-auto pb-1">
        <Chip
          active={selectedId === null}
          onClick={() => setOpen(true)}
          className="shrink-0"
          title="Voir toutes les catégories"
        >
          <LayoutGrid className="h-3.5 w-3.5" />
          Tout
        </Chip>
        {top.map(({ node }) => (
          <Chip
            key={node.id}
            active={node.id === selectedId}
            onClick={() => onSelect(node.id === selectedId ? null : node.id)}
            title={`${node.name} — ${counts.get(node.id) ?? 0} produit(s)`}
            className="shrink-0"
          >
            {node.name}
          </Chip>
        ))}
      </ChipGroup>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>Toutes les catégories</DialogTitle>
            <DialogDescription>
              Faites défiler et choisissez la catégorie souhaitée.
            </DialogDescription>
          </DialogHeader>

          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-faint" />
            <Input aria-label="Filtrer les catégories"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Filtrer les catégories…"
              className="pl-9"
              autoFocus
            />
          </div>

          <div className="max-h-[55vh] overflow-y-auto rounded-control border border-line">
            <button
              type="button"
              onClick={() => choose(null)}
              className={cn(
                "flex w-full items-center justify-between gap-3 border-b border-line px-3 py-2.5 text-left text-body font-medium",
                selectedId === null
                  ? "bg-primary-soft text-primary"
                  : "text-ink hover:bg-subtle",
              )}
            >
              <span className="inline-flex items-center gap-2">
                <LayoutGrid className="h-4 w-4" />
                Toutes les catégories
              </span>
            </button>

            {visible.map(({ node, depth }) => (
              <button
                key={node.id}
                type="button"
                onClick={() => choose(node.id)}
                className={cn(
                  "flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-body",
                  node.id === selectedId
                    ? "bg-primary-soft text-primary"
                    : "text-ink hover:bg-subtle",
                )}
                style={{ paddingLeft: 12 + depth * 16 }}
              >
                <span className="truncate">{node.name}</span>
                <span className="shrink-0 text-tiny tabular-nums text-faint">
                  {counts.get(node.id) ?? 0}
                </span>
              </button>
            ))}

            {visible.length === 0 && (
              <p className="px-3 py-6 text-center text-body text-muted">
                Aucune catégorie ne correspond à cette recherche.
              </p>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
