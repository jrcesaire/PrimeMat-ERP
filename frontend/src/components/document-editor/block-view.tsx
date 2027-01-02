/**
 * Contenu d'un bloc, tel qu'il s'imprime.
 *
 * Mesures et règles identiques à `backend/resources/templates/quote_design.html` :
 * toute retouche doit se faire des deux côtés.
 */
"use client";

import type { CSSProperties } from "react";
import { ImageIcon } from "lucide-react";

import {
  fillText,
  infoLines,
  type Block,
  type DesignField,
  type DesignItem,
  type DesignValues,
} from "@/lib/document-design";

const textStyle = (block: Block): CSSProperties => ({
  fontSize: block.size,
  color: block.color || undefined,
  fontWeight: block.bold ? 700 : undefined,
  textTransform: block.caps ? "uppercase" : undefined,
});

const LINES: CSSProperties = { whiteSpace: "pre-wrap" };
const SOFT: CSSProperties = { fontSize: "0.9em", opacity: 0.72 };
const PAIR: CSSProperties = {
  display: "flex",
  justifyContent: "space-between",
  gap: 16,
  textAlign: "left",
};

/**
 * Empilement : fonds, puis filigrane, puis textes. Un élément qui porte un fond
 * ne reçoit donc pas de z-index, seul son contenu.
 */
export const INK: CSSProperties = { position: "relative", zIndex: 1 };

/** Blocs portant un fond : ils élèvent eux-mêmes leurs textes. */
export const hasFill = (block: Block) => block.type === "items" || block.type === "totals";

interface BlockViewProps {
  block: Block;
  values: DesignValues;
  known: DesignField[];
  ink: string;
}

/** Rappel affiché dans l'éditeur seulement, quand le bloc n'imprimerait rien. */
function Empty({ children }: { children: string }) {
  return <div style={{ fontSize: 11, fontStyle: "italic", opacity: 0.6 }}>{children}</div>;
}

export function BlockView({ block, values, known, ink }: BlockViewProps) {
  const { fields } = values;
  const label = (text: string) => (
    <div style={{ fontWeight: 600, color: block.label_color || undefined }}>{text}</div>
  );

  switch (block.type) {
    case "logo":
      return values.logo ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={values.logo}
          alt="Logo"
          draggable={false}
          style={{ display: "inline-block", width: block.width, verticalAlign: "top" }}
        />
      ) : (
        <span
          style={{
            display: "inline-block",
            padding: "14px 18px",
            border: "1.5px solid currentColor",
            fontSize: 20,
            fontWeight: 700,
          }}
        >
          {values.monogram}
        </span>
      );
    case "image":
      return block.src ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={block.src}
          alt=""
          draggable={false}
          style={{ display: "inline-block", width: block.width, verticalAlign: "top" }}
        />
      ) : (
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            justifyContent: "center",
            gap: 8,
            width: block.width,
            maxWidth: "100%",
            height: 60,
            border: "1px dashed currentColor",
            fontSize: 11,
            opacity: 0.6,
          }}
        >
          <ImageIcon size={16} aria-hidden="true" /> Image à choisir
        </div>
      );
    case "text": {
      const text = fillText(block.text, fields);
      return text ? (
        <div style={{ ...LINES, ...textStyle(block) }}>{text}</div>
      ) : (
        <Empty>Texte vide</Empty>
      );
    }
    case "info": {
      const lines = infoLines(block, fields, known);
      if (!lines.length) return <Empty>Information non renseignée</Empty>;
      return (
        <div style={textStyle(block)}>
          {lines.map((line, i) => (
            <div key={i} style={LINES}>
              {line}
            </div>
          ))}
        </div>
      );
    }
    case "pair": {
      const lines = infoLines(block, fields, known);
      if (!lines.length) return <Empty>Information non renseignée</Empty>;
      return (
        <div style={{ fontSize: block.size }}>
          {label(block.label)}
          {lines.map((line, i) => (
            <div key={i} style={{ ...LINES, ...textStyle(block) }}>
              {line}
            </div>
          ))}
        </div>
      );
    }
    case "terms":
      if (!values.terms) return <Empty>Aucune condition de vente enregistrée</Empty>;
      return (
        <div style={textStyle(block)}>
          {block.label && label(block.label)}
          <div style={LINES}>{values.terms}</div>
        </div>
      );
    case "signature":
      return (
        <div style={textStyle(block)}>
          <div style={LINES}>{fillText(block.text, fields)}</div>
          <div style={{ height: block.height }} />
          <div style={{ ...LINES, fontWeight: 600 }}>{fillText(block.label, fields)}</div>
        </div>
      );
    case "qr":
      return (
        <div style={textStyle(block)}>
          {values.qr ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={values.qr}
              alt="QR de paiement"
              draggable={false}
              style={{ display: "inline-block", width: block.width, verticalAlign: "top" }}
            />
          ) : (
            <Empty>Aucun QR de paiement enregistré</Empty>
          )}
          {values.qr && block.label && <div style={LINES}>{block.label}</div>}
        </div>
      );
    case "line":
      return (
        <div
          style={{
            borderTop: `${block.thickness}px ${block.dash ? "dashed" : "solid"} ${block.color || ink}`,
          }}
        />
      );
    case "space":
      return <div style={{ height: block.height }} />;
    case "totals":
      return (
        <div style={{ fontSize: block.size }}>
          {values.totals.map(([name, value]) => (
            <div key={name} style={{ ...PAIR, ...INK, padding: "2px 0" }}>
              <span>{name}</span>
              <b>{value}</b>
            </div>
          ))}
          <div
            style={{
              ...PAIR,
              marginTop: 6,
              fontWeight: 700,
              fontSize: block.size * 1.25,
              color: block.color || undefined,
              ...(block.fill
                ? { background: block.fill, padding: "8px 10px", borderRadius: 4 }
                : { borderTop: `1.5px solid ${block.color || ink}`, padding: "8px 0" }),
            }}
          >
            <span style={INK}>{block.label || "Total"}</span>
            <span style={{ ...INK, whiteSpace: "nowrap" }}>{fields.montant}</span>
          </div>
        </div>
      );
    case "items":
      return <ItemsTable block={block} items={values.items} />;
  }
}

const COLUMN_ALIGN = {
  number: "center",
  name: "left",
  quantity: "right",
  price: "right",
  amount: "right",
} as const;

function ItemsTable({ block, items }: { block: Block; items: DesignItem[] }) {
  const columns = block.columns.filter((column) => column.shown);
  const all = columns.reduce((sum, column) => sum + column.width, 0) || 1;
  const rule = `1px solid ${block.line_color || "transparent"}`;
  let line = 0;

  return (
    <table
      style={{
        width: "100%",
        borderCollapse: "collapse",
        tableLayout: "fixed",
        fontSize: block.size,
        textAlign: "left",
      }}
    >
      <thead>
        <tr>
          {columns.map((column) => (
            <th
              key={column.key}
              scope="col"
              style={{
                width: `${(column.width / all) * 100}%`,
                padding: "7px 8px",
                fontWeight: 600,
                textAlign: COLUMN_ALIGN[column.key],
                borderBottom: `1.5px solid ${block.line_color || "transparent"}`,
                background: block.head_fill || undefined,
                color: block.head_color || undefined,
              }}
            >
              <div style={INK}>{column.label}</div>
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {items.map((item, index) => {
          if (item.kind !== "line") {
            return (
              <tr key={index}>
                <td
                  colSpan={columns.length}
                  style={{
                    padding: "7px 8px",
                    borderBottom: rule,
                    fontWeight: item.kind === "section" ? 700 : undefined,
                    textAlign: item.kind === "section" ? "left" : "right",
                  }}
                >
                  <div style={INK}>
                    {item.kind === "section"
                      ? item.name
                      : `Sous-total ${item.name} : ${item.amount}`}
                  </div>
                </td>
              </tr>
            );
          }
          line += 1;
          const striped = block.fill && line % 2 === 0;
          return (
            <tr key={index}>
              {columns.map((column) => (
                <td
                  key={column.key}
                  style={{
                    padding: "7px 8px",
                    verticalAlign: "top",
                    borderBottom: rule,
                    textAlign: COLUMN_ALIGN[column.key],
                    background: striped ? block.fill : undefined,
                  }}
                >
                  <div style={INK}>
                    {item[column.key]}
                    {column.key === "name" && item.variant && ` (${item.variant})`}
                    {column.key === "name" &&
                      item.details?.map((detail) => (
                        <div key={detail} style={SOFT}>
                          {detail}
                        </div>
                      ))}
                    {column.key === "quantity" && item.unit && (
                      <div style={SOFT}>{item.unit}</div>
                    )}
                  </div>
                </td>
              ))}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
