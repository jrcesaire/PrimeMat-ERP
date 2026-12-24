/**
 * Sections d'un devis ou d'une facture.
 *
 * À l'écran, une section commence sur une ligne (`section` = son titre) et court
 * jusqu'à la suivante. Le serveur, lui, enregistre le titre sur chaque ligne.
 */
export interface SectionedLine {
  key: number;
  /** Titre de la section commençant à cette ligne ; absent = même section. */
  section?: string;
}

export interface DocumentSection<T extends SectionedLine> {
  /** Titre enregistré ; `null` pour les lignes placées avant toute section. */
  name: string | null;
  lines: T[];
}

/** Regroupe les lignes ; une section sans titre devient « Section 1 », etc. */
export function documentSections<T extends SectionedLine>(
  lines: T[],
): DocumentSection<T>[] {
  const sections: DocumentSection<T>[] = [];
  let titled = 0;
  for (const line of lines) {
    if (line.section !== undefined) {
      titled += 1;
      sections.push({ name: line.section.trim() || `Section ${titled}`, lines: [line] });
    } else if (sections.length === 0) {
      sections.push({ name: null, lines: [line] });
    } else {
      sections[sections.length - 1].lines.push(line);
    }
  }
  return sections;
}

/** Titre de section de chaque ligne, par clé — ce que le serveur enregistre. */
export function sectionNames(lines: SectionedLine[]): Map<number, string | null> {
  const names = new Map<number, string | null>();
  for (const section of documentSections(lines)) {
    for (const line of section.lines) names.set(line.key, section.name);
  }
  return names;
}

/** Titres enregistrés → débuts de section affichés. */
export function sectionStarts(
  names: (string | null | undefined)[],
): (string | undefined)[] {
  return names.map((name, index) =>
    name && name !== names[index - 1] ? name : undefined,
  );
}

/** Retire une ligne ; si elle ouvrait une section, la suivante la reprend. */
export function removeSectionedLine<T extends SectionedLine>(lines: T[], key: number): T[] {
  const index = lines.findIndex((line) => line.key === key);
  if (index < 0) return lines;
  const { section } = lines[index];
  return lines
    .filter((line) => line.key !== key)
    .map((line, i) =>
      i === index && section !== undefined && line.section === undefined
        ? { ...line, section }
        : line,
    );
}

/** Insère une ligne à la fin de la section contenant `key`. */
export function insertInSection<T extends SectionedLine>(
  lines: T[],
  key: number,
  added: T,
): T[] {
  const start = lines.findIndex((line) => line.key === key);
  const next = lines.findIndex((line, i) => i > start && line.section !== undefined);
  const at = next < 0 ? lines.length : next;
  return [...lines.slice(0, at), added, ...lines.slice(at)];
}
