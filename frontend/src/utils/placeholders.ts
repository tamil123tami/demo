const MULTI_SYNTAX_RE =
  /\$\{([a-zA-Z_][a-zA-Z0-9_]*)\}|\{\{([a-zA-Z_][a-zA-Z0-9_]*)\}\}|%\(([a-zA-Z_][a-zA-Z0-9_]*)\)s|\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g;

const STATIC_CODE_RE =
  /(?<![A-Za-z0-9_{./:])(?=[A-Z0-9_-]*[A-Z])(?=[A-Z0-9_-]*\d)[A-Z0-9][A-Z0-9_-]+[A-Z0-9](?![A-Za-z0-9_}-])/g;

export function extractPlaceholders(text: string): string[] {
  const seen: string[] = [];
  MULTI_SYNTAX_RE.lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = MULTI_SYNTAX_RE.exec(text || "")) !== null) {
    const name = match[1] || match[2] || match[3] || match[4];
    if (name && !seen.includes(name)) {
      seen.push(name);
    }
  }
  return seen;
}

export function extractStaticCodes(text: string): string[] {
  if (!text) return [];
  const scrubbed = text
    .replace(MULTI_SYNTAX_RE, " ")
    .replace(/https?:\/\/[^\s<>"{}|\\^`]+/g, " ")
    .replace(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g, " ");
  const matches = scrubbed.match(STATIC_CODE_RE) || [];
  return Array.from(new Set(matches));
}

export interface TextToken {
  kind: "text" | "placeholder" | "brand" | "static_code";
  value: string;
}

function escapeRegExp(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

export function tokenizeHighlightedText(
  text: string,
  brandNames: string[] = []
): TextToken[] {
  if (!text) return [];

  const sortedBrands = Array.from(new Set(brandNames.map((b) => b.trim()).filter(Boolean))).sort(
    (a, b) => b.length - a.length
  );
  const phPattern =
    "\\$\\{[a-zA-Z_][a-zA-Z0-9_]*\\}|\\{\\{[a-zA-Z_][a-zA-Z0-9_]*\\}\\}|%\\([a-zA-Z_][a-zA-Z0-9_]*\\)s|\\{[a-zA-Z_][a-zA-Z0-9_]*\\}";
  const staticPattern =
    "(?<![A-Za-z0-9_{./:])(?=[A-Z0-9_-]*[A-Z])(?=[A-Z0-9_-]*\\d)[A-Z0-9][A-Z0-9_-]+[A-Z0-9](?![A-Za-z0-9_}-])";
  const brandPattern = sortedBrands.length
    ? `(?<![A-Za-z0-9_])(?:${sortedBrands.map(escapeRegExp).join("|")})(?![A-Za-z0-9_])`
    : null;

  const combinedParts = [`(${phPattern})`, `(${staticPattern})`];
  if (brandPattern) {
    combinedParts.push(`(${brandPattern})`);
  }
  const scanner = new RegExp(combinedParts.join("|"), "g");

  const tokens: TextToken[] = [];
  let cursor = 0;
  let match: RegExpExecArray | null;
  while ((match = scanner.exec(text)) !== null) {
    if (match.index > cursor) {
      tokens.push({ kind: "text", value: text.slice(cursor, match.index) });
    }
    if (match[1]) {
      tokens.push({ kind: "placeholder", value: match[1] });
    } else if (match[2]) {
      tokens.push({ kind: "static_code", value: match[2] });
    } else if (match[3]) {
      tokens.push({ kind: "brand", value: match[3] });
    }
    cursor = match.index + match[0].length;
  }
  if (cursor < text.length) {
    tokens.push({ kind: "text", value: text.slice(cursor) });
  }
  return tokens;
}
