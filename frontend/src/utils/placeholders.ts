const MULTI_SYNTAX_RE =
  /\$\{([a-zA-Z_][a-zA-Z0-9_]*)\}|\{\{([a-zA-Z_][a-zA-Z0-9_]*)\}\}|%\(([a-zA-Z_][a-zA-Z0-9_]*)\)s|\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g;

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
