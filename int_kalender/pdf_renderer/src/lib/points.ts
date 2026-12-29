export interface PointPart {
  text: string;
  bold: boolean;
}

export interface Point {
  parts: PointPart[];
  reference?: string;
}

/**
 * Split a prayer point into its printed pieces.
 *
 * A word between two pairs of asterisks is printed bold. Text after a vertical bar is the Bible
 * reference of the point: "**Frieden** in unseren Familien | Phil 4,7".
 */
export function parsePoint(raw: string): Point {
  const [body, ...rest] = raw.split('|');
  const reference = rest.join('|').trim() || undefined;
  const parts = body
    .replace(/\s*\n\s*/g, ' ')
    .trim()
    .split(/(\*\*[^*]+\*\*)/)
    .filter((piece) => piece !== '')
    .map((piece) => piece.startsWith('**') && piece.endsWith('**')
      ? { text: piece.slice(2, -2), bold: true }
      : { text: piece, bold: false });
  return { parts, reference };
}

/** Return the printed text of the point without the markup, for size estimates. */
export function pointLength(raw: string) {
  return parsePoint(raw).parts.reduce((sum, part) => sum + part.text.length, 0);
}
