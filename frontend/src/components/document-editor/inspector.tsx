/** Réglages de l'élément choisi sur la page, puis de sa colonne et sa rangée. */
"use client";

import { useId, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Group,
  ImageUp,
  Trash2,
  Ungroup,
  X,
} from "lucide-react";

import {
  CheckField,
  ColorField,
  NumberField,
  PanelSection,
} from "@/components/document-editor/controls";
import type { Selection } from "@/components/document-editor/page-canvas";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import {
  blockLabel,
  findBlock,
  findRow,
  isRowRemovable,
  MAX_COLUMNS,
  mergeBlocks,
  moveBlock,
  moveRow,
  PAGE_WIDTH,
  removeBlock,
  removeRow,
  setColumns,
  splitBlock,
  toggleZoneField,
  updateBlock,
  updateCell,
  updateRow,
  usedColors,
  zoneShows,
  type Block,
  type Cell,
  type Design,
  type DesignField,
  type ItemColumn,
  type Row,
} from "@/lib/document-design";
import { readImage } from "@/lib/image-file";

type Change = (change: (design: Design) => Design, gesture?: string) => void;

function IconButton({
  label,
  disabled,
  onClick,
  children,
}: {
  label: string;
  disabled?: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <Button
      type="button"
      variant="outline"
      size="icon"
      className="h-8 w-8"
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
    >
      {children}
    </Button>
  );
}

export function Inspector({
  design,
  known,
  selection,
  onSelect,
  change,
}: {
  design: Design;
  known: DesignField[];
  selection: Selection | null;
  onSelect: (selection: Selection | null) => void;
  change: Change;
}) {
  const place = selection && findRow(design, selection.row);
  const cell = place?.row.cells.find((item) => item.id === selection?.cell);
  if (!selection || !place || !cell) {
    return (
      <p className="text-body text-muted">
        Cliquez un élément ou une colonne de la page pour voir ses réglages.
      </p>
    );
  }
  const found = selection.block ? findBlock(design, selection.block) : null;
  const used = usedColors(design);

  return (
    <div className="space-y-4">
      {found && (
        <BlockSettings
          key={found.block.id}
          design={design}
          block={found.block}
          known={known}
          used={used}
          change={change}
          onRemoved={() => onSelect({ ...selection, block: null })}
          onMoved={(cellId) => onSelect({ ...selection, cell: cellId })}
        />
      )}
      <CellSettings row={place.row} cell={cell} change={change} />
      <RowSettings
        design={design}
        row={place.row}
        used={used}
        change={change}
        onRemoved={() => onSelect(null)}
      />
    </div>
  );
}

// --------------------------------------------------------------------------- //
// Bloc
// --------------------------------------------------------------------------- //
function BlockSettings({
  design,
  block,
  known,
  used,
  change,
  onRemoved,
  onMoved,
}: {
  design: Design;
  block: Block;
  known: DesignField[];
  used: string[];
  change: Change;
  onRemoved: () => void;
  onMoved: (cellId: string) => void;
}) {
  const set = (patch: Partial<Block>, gesture = Object.keys(patch).join()) =>
    change((d) => updateBlock(d, block.id, patch), `${block.id}-${gesture}`);
  const { type } = block;
  const has = (...types: Block["type"][]) => types.includes(type);

  const place = findBlock(design, block.id);
  if (!place) return null;
  const { cells } = place.row;
  const column = cells.findIndex((cell) => cell.id === place.cell.id);
  const count = place.cell.blocks.length;
  const beside = (step: number) => {
    const target = cells[column + step];
    if (!target) return;
    change((d) => moveBlock(d, block.id, target.id, target.blocks.length));
    onMoved(target.id);
  };
  const within = (index: number) => change((d) => moveBlock(d, block.id, place.cell.id, index));
  const touching =
    place.cell.blocks[place.blockIndex - 1]?.type === "info" ||
    place.cell.blocks[place.blockIndex + 1]?.type === "info";

  return (
    <PanelSection title={blockLabel(block)}>
      <div className="flex flex-wrap gap-1.5">
        <IconButton
          label="Monter l'élément"
          disabled={!place.blockIndex}
          onClick={() => within(place.blockIndex - 1)}
        >
          <ArrowUp className="h-4 w-4" aria-hidden="true" />
        </IconButton>
        <IconButton
          label="Descendre l'élément"
          disabled={place.blockIndex === count - 1}
          onClick={() => within(place.blockIndex + 2)}
        >
          <ArrowDown className="h-4 w-4" aria-hidden="true" />
        </IconButton>
        <IconButton label="Colonne de gauche" disabled={!column} onClick={() => beside(-1)}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        </IconButton>
        <IconButton
          label="Colonne de droite"
          disabled={column === cells.length - 1}
          onClick={() => beside(1)}
        >
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </IconButton>
        {type !== "items" && (
          <IconButton
            label="Supprimer l'élément"
            onClick={() => {
              change((d) => removeBlock(d, block.id));
              onRemoved();
            }}
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
          </IconButton>
        )}
      </div>

      {type === "image" && <ImagePicker block={block} set={set} />}
      {has("text", "signature") && (
        <TextWithFields
          label={has("signature") ? "Au-dessus de la signature" : "Texte"}
          value={block.text}
          known={known}
          onChange={(text) => set({ text })}
        />
      )}
      {has("pair", "terms", "signature", "totals", "qr") && (
        <LabelledInput
          label={
            type === "signature"
              ? "Sous la signature"
              : type === "totals"
                ? "Libellé du total"
                : type === "qr"
                  ? "Sous le QR"
                  : "Titre"
          }
          value={block.label}
          placeholder={type === "totals" ? "Total" : undefined}
          maxLength={300}
          onChange={(label) => set({ label })}
        />
      )}
      {has("info", "pair") && (
        <>
          <FieldList
            fields={block.fields}
            known={known}
            onChange={(fields) => set({ fields }, `fields-${fields.join()}`)}
          />
          {type === "info" && (
            <div className="grid grid-cols-2 gap-2">
              <Button
                size="sm"
                variant="outline"
                disabled={block.fields.length < 2}
                onClick={() => change((d) => splitBlock(d, block.id))}
              >
                <Ungroup className="h-4 w-4" aria-hidden="true" /> Séparer
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={!touching}
                onClick={() => change((d) => mergeBlocks(d, block.id))}
              >
                <Group className="h-4 w-4" aria-hidden="true" /> Regrouper
              </Button>
            </div>
          )}
          <div>
            <CheckField
              label="Afficher les préfixes (Tél., N° RCCM…)"
              checked={block.prefixes}
              onChange={(prefixes) => set({ prefixes })}
            />
            <CheckField
              label="Sur une seule ligne"
              checked={block.inline}
              onChange={(inline) => set({ inline })}
            />
          </div>
        </>
      )}

      {has("logo", "image", "qr") && (
        <NumberField
          label="Largeur"
          value={block.width}
          min={10}
          max={PAGE_WIDTH}
          onChange={(width) => set({ width })}
        />
      )}
      {has("space", "signature") && (
        <NumberField
          label={type === "signature" ? "Place pour signer" : "Hauteur"}
          value={block.height}
          min={0}
          max={600}
          onChange={(height) => set({ height })}
        />
      )}
      {type === "line" && (
        <>
          <NumberField
            label="Épaisseur"
            value={block.thickness}
            min={0.5}
            max={20}
            step={0.5}
            onChange={(thickness) => set({ thickness })}
          />
          <CheckField
            label="En tirets"
            checked={block.dash}
            onChange={(dash) => set({ dash })}
          />
        </>
      )}

      {has("text", "info", "pair", "terms", "signature", "totals", "items", "qr") && (
        <NumberField
          label="Taille du texte"
          value={block.size}
          min={6}
          max={72}
          onChange={(size) => set({ size })}
        />
      )}
      {has("text", "info", "pair", "terms", "signature", "qr") && (
        <div className="flex flex-wrap gap-x-5">
          <CheckField label="Gras" checked={block.bold} onChange={(bold) => set({ bold })} />
          <CheckField label="Majuscules" checked={block.caps} onChange={(caps) => set({ caps })} />
        </div>
      )}
      {has("text", "info", "pair", "terms", "signature", "totals", "line", "qr") && (
        <ColorField
          label={type === "line" ? "Couleur" : type === "totals" ? "Couleur du total" : "Couleur du texte"}
          value={block.color}
          used={used}
          none="Couleur du document"
          onChange={(color) => set({ color })}
        />
      )}
      {has("pair", "terms") && (
        <ColorField
          label="Couleur du titre"
          value={block.label_color}
          used={used}
          none="Couleur du document"
          onChange={(label_color) => set({ label_color })}
        />
      )}
      {type === "totals" && (
        <ColorField
          label="Fond du total"
          value={block.fill}
          used={used}
          none="Sans fond"
          onChange={(fill) => set({ fill })}
        />
      )}
      {type === "items" && (
        <>
          <ColumnsSettings columns={block.columns} set={set} />
          <ColorField
            label="Lignes du tableau"
            value={block.line_color}
            used={used}
            none="Sans lignes"
            onChange={(line_color) => set({ line_color })}
          />
          <ColorField
            label="Fond de l'en-tête"
            value={block.head_fill}
            used={used}
            none="Sans fond"
            onChange={(head_fill) => set({ head_fill })}
          />
          <ColorField
            label="Texte de l'en-tête"
            value={block.head_color}
            used={used}
            none="Couleur du document"
            onChange={(head_color) => set({ head_color })}
          />
          <ColorField
            label="Fond d'une ligne sur deux"
            value={block.fill}
            used={used}
            none="Sans fond"
            onChange={(fill) => set({ fill })}
          />
        </>
      )}
    </PanelSection>
  );
}

function LabelledInput({
  label,
  ...props
}: {
  label: string;
  value: string;
  placeholder?: string;
  maxLength: number;
  onChange: (value: string) => void;
}) {
  const id = useId();
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-small text-muted">
        {label}
      </label>
      <Input
        id={id}
        className="h-9"
        value={props.value}
        placeholder={props.placeholder}
        maxLength={props.maxLength}
        onChange={(event) => props.onChange(event.target.value)}
      />
    </div>
  );
}

function FieldOptions({ known, hide = [] }: { known: DesignField[]; hide?: string[] }) {
  const groups = {
    company: "Entreprise",
    payment: "Paiement",
    branch: "Succursale",
    client: "Client",
    quote: "Devis",
  } as const;
  return (Object.keys(groups) as (keyof typeof groups)[]).map((group) => (
    <optgroup key={group} label={groups[group]}>
      {known
        .filter((field) => field.group === group && !hide.includes(field.key))
        .map((field) => (
          <option key={field.key} value={field.key}>
            {field.label}
          </option>
        ))}
    </optgroup>
  ));
}

/** Texte libre où s'insèrent des informations du devis (`{numero}`, `{date}`…). */
function TextWithFields({
  label,
  value,
  known,
  onChange,
}: {
  label: string;
  value: string;
  known: DesignField[];
  onChange: (value: string) => void;
}) {
  const id = useId();
  const caret = useRef<number | null>(null);
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-small text-muted">
        {label}
      </label>
      <Textarea
        id={id}
        rows={3}
        maxLength={5000}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onSelect={(event) => (caret.current = event.currentTarget.selectionEnd)}
      />
      <Select
        className="h-9"
        aria-label="Insérer une information"
        value=""
        onChange={(event) => {
          const at = caret.current ?? value.length;
          const before = value.slice(0, at);
          const space = before && !/\s$/.test(before) ? " " : "";
          onChange(`${before}${space}{${event.target.value}}${value.slice(at)}`);
        }}
      >
        <option value="">Insérer une information…</option>
        <FieldOptions known={known} />
      </Select>
    </div>
  );
}

function FieldList({
  fields,
  known,
  onChange,
}: {
  fields: string[];
  known: DesignField[];
  onChange: (fields: string[]) => void;
}) {
  const swap = (index: number) => {
    const next = [...fields];
    [next[index - 1], next[index]] = [next[index], next[index - 1]];
    onChange(next);
  };
  return (
    <div className="space-y-1.5">
      <span className="block text-small text-muted">Informations affichées</span>
      <ul className="space-y-1">
        {fields.map((key, index) => {
          const label = known.find((field) => field.key === key)?.label ?? key;
          return (
            <li key={key} className="flex items-center gap-1 text-body text-ink">
              <span className="min-w-0 flex-1 truncate">{label}</span>
              <IconButton label={`Monter ${label}`} disabled={!index} onClick={() => swap(index)}>
                <ArrowUp className="h-4 w-4" aria-hidden="true" />
              </IconButton>
              <IconButton
                label={`Retirer ${label}`}
                onClick={() => onChange(fields.filter((item) => item !== key))}
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </IconButton>
            </li>
          );
        })}
      </ul>
      <Select
        className="h-9"
        aria-label="Ajouter une information"
        value=""
        onChange={(event) => onChange([...fields, event.target.value])}
      >
        <option value="">Ajouter une information…</option>
        <FieldOptions known={known} hide={fields} />
      </Select>
    </div>
  );
}

function ImagePicker({ block, set }: { block: Block; set: (patch: Partial<Block>) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="space-y-1">
      <Button
        size="sm"
        variant="outline"
        className="w-full"
        onClick={() => input.current?.click()}
      >
        <ImageUp className="h-4 w-4" aria-hidden="true" />
        {block.src ? "Changer l'image" : "Choisir une image"}
      </Button>
      {error && (
        <p role="alert" className="text-small text-danger">
          {error}
        </p>
      )}
      <input
        ref={input}
        type="file"
        accept="image/png,image/jpeg"
        className="hidden"
        onChange={async (event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (!file) return;
          try {
            const { src } = await readImage(file);
            setError(null);
            set({ src });
          } catch (reason) {
            setError((reason as Error).message);
          }
        }}
      />
    </div>
  );
}

const COLUMN_NAMES: Record<ItemColumn["key"], string> = {
  number: "Numéro",
  name: "Désignation",
  quantity: "Quantité",
  price: "Prix unitaire",
  amount: "Montant",
};

function ColumnsSettings({
  columns,
  set,
}: {
  columns: ItemColumn[];
  set: (patch: Partial<Block>, gesture?: string) => void;
}) {
  const update = (key: ItemColumn["key"], patch: Partial<ItemColumn>, gesture: string) =>
    set(
      { columns: columns.map((item) => (item.key === key ? { ...item, ...patch } : item)) },
      `${key}-${gesture}`,
    );
  const shown = columns.filter((column) => column.shown).length;
  return (
    <div className="space-y-2">
      <span className="block text-small text-muted">Colonnes du tableau : titre et largeur</span>
      {columns.map((column) => {
        const name = COLUMN_NAMES[column.key];
        return (
          <div key={column.key} className="space-y-1">
            <CheckField
              label={name}
              checked={column.shown}
              onChange={(next) => (next || shown > 1) && update(column.key, { shown: next }, "shown")}
            />
            {column.shown && (
              <div className="grid grid-cols-[1fr_72px] gap-2">
                <Input
                  className="h-9"
                  aria-label={`Titre de la colonne ${name}`}
                  maxLength={60}
                  value={column.label}
                  onChange={(event) => update(column.key, { label: event.target.value }, "label")}
                />
                <Input
                  className="h-9"
                  type="number"
                  min={4}
                  max={100}
                  aria-label={`Largeur de la colonne ${name}`}
                  value={column.width}
                  onChange={(event) => {
                    const width = event.target.valueAsNumber;
                    if (width >= 4 && width <= 100) update(column.key, { width }, "width");
                  }}
                />
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

// --------------------------------------------------------------------------- //
// Colonne et rangée
// --------------------------------------------------------------------------- //
function Choice<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: [T, string][];
  onChange: (value: T) => void;
}) {
  const id = useId();
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-small text-muted">
        {label}
      </label>
      <Select
        id={id}
        className="h-9"
        value={value}
        onChange={(event) => onChange(event.target.value as T)}
      >
        {options.map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </Select>
    </div>
  );
}

function CellSettings({ row, cell, change }: { row: Row; cell: Cell; change: Change }) {
  return (
    <PanelSection title={`Colonne ${row.cells.indexOf(cell) + 1} sur ${row.cells.length}`}>
      <div className="grid grid-cols-2 gap-2">
        <Choice
          label="Alignement"
          value={cell.align}
          options={[
            ["left", "À gauche"],
            ["center", "Au centre"],
            ["right", "À droite"],
          ]}
          onChange={(align) => change((d) => updateCell(d, cell.id, { align }))}
        />
        <Choice
          label="Hauteur"
          value={cell.valign}
          options={[
            ["top", "En haut"],
            ["middle", "Au milieu"],
            ["bottom", "En bas"],
          ]}
          onChange={(valign) => change((d) => updateCell(d, cell.id, { valign }))}
        />
      </div>
    </PanelSection>
  );
}

function RowSettings({
  design,
  row,
  used,
  change,
  onRemoved,
}: {
  design: Design;
  row: Row;
  used: string[];
  change: Change;
  onRemoved: () => void;
}) {
  const place = findRow(design, row.id);
  if (!place) return null;
  const set = (patch: Partial<Row>) =>
    change((d) => updateRow(d, row.id, patch), `${row.id}-${Object.keys(patch).join()}`);
  return (
    <PanelSection title="Rangée">
      <div className="flex flex-wrap gap-1.5">
        <IconButton
          label="Monter la rangée"
          disabled={!place.index}
          onClick={() => change((d) => moveRow(d, row.id, place.zone, place.index - 1))}
        >
          <ArrowUp className="h-4 w-4" aria-hidden="true" />
        </IconButton>
        <IconButton
          label="Descendre la rangée"
          disabled={place.index === design[place.zone].length - 1}
          onClick={() => change((d) => moveRow(d, row.id, place.zone, place.index + 2))}
        >
          <ArrowDown className="h-4 w-4" aria-hidden="true" />
        </IconButton>
        {isRowRemovable(row) && (
          <IconButton
            label="Supprimer la rangée"
            onClick={() => {
              change((d) => removeRow(d, row.id));
              onRemoved();
            }}
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
          </IconButton>
        )}
      </div>
      <div className="grid grid-cols-2 gap-2">
        <NumberField
          label="Colonnes (1 à 9)"
          value={row.cells.length}
          min={1}
          max={MAX_COLUMNS}
          onChange={(count) => change((d) => setColumns(d, row.id, count))}
        />
        <NumberField
          label="Entre les colonnes"
          value={row.gap}
          min={0}
          max={100}
          onChange={(gap) => set({ gap })}
        />
        <NumberField
          label="Espace au-dessus"
          value={row.before}
          min={0}
          max={300}
          onChange={(before) => set({ before })}
        />
        <NumberField
          label="Marge intérieure"
          value={row.padding}
          min={0}
          max={100}
          onChange={(padding) => set({ padding })}
        />
      </div>
      <ColorField
        label="Fond de la rangée"
        value={row.fill}
        used={used}
        none="Sans fond"
        onChange={(fill) => set({ fill })}
      />
      <CheckField
        label="Fond jusqu'aux bords de la page"
        checked={row.bleed}
        onChange={(bleed) => set({ bleed })}
      />
    </PanelSection>
  );
}

// --------------------------------------------------------------------------- //
// Page, en-tête et pied de page
// --------------------------------------------------------------------------- //
export function PageSettings({
  design,
  known,
  change,
}: {
  design: Design;
  known: DesignField[];
  change: Change;
}) {
  const { page } = design;
  const set = (patch: Partial<Design["page"]>) =>
    change(
      (d) => ({ ...d, page: { ...d.page, ...patch } }),
      `page-${Object.keys(patch).join()}`,
    );
  const company = known.filter((field) => ["company", "payment", "branch"].includes(field.group));

  return (
    <div className="space-y-4">
      {(["header", "footer"] as const).map((zone) => (
        <PanelSection
          key={zone}
          title={zone === "header" ? "Informations en en-tête" : "Informations en pied de page"}
        >
          <div>
            {company.map((field) => (
              <CheckField
                key={field.key}
                label={field.label}
                checked={zoneShows(design, zone, field.key)}
                onChange={() => change((d) => toggleZoneField(d, zone, field.key))}
              />
            ))}
          </div>
        </PanelSection>
      ))}
      <PanelSection title="Page">
        <CheckField
          label="Répéter l'en-tête sur chaque page"
          checked={page.repeat_header}
          onChange={(repeat_header) => set({ repeat_header })}
        />
        <div className="grid grid-cols-2 gap-2">
          <NumberField
            label="Marges de côté"
            value={page.margin_x}
            min={0}
            max={150}
            onChange={(margin_x) => set({ margin_x })}
          />
          <NumberField
            label="Marge du haut"
            value={page.margin_top}
            min={0}
            max={200}
            onChange={(margin_top) => set({ margin_top })}
          />
          <NumberField
            label="Marge du bas"
            value={page.margin_bottom}
            min={20}
            max={200}
            onChange={(margin_bottom) => set({ margin_bottom })}
          />
        </div>
        <ColorField
          label="Couleur du texte du document"
          value={page.color}
          used={usedColors(design)}
          none="Couleur par défaut"
          onChange={(color) => set({ color })}
        />
      </PanelSection>
    </div>
  );
}
