import React from "react";
import { tokenizeHighlightedText } from "../utils/placeholders";

interface HighlightedTextProps {
  text: string;
  brandNames?: string[];
  emptyLabel?: string;
}

export const HighlightedText: React.FC<HighlightedTextProps> = ({
  text,
  brandNames = [],
  emptyLabel = "(empty)",
}) => {
  if (!text) {
    return <span className="italic text-slate-400">{emptyLabel}</span>;
  }

  const tokens = tokenizeHighlightedText(text, brandNames);
  return (
    <span className="whitespace-pre-wrap break-words leading-relaxed">
      {tokens.map((tok, idx) => {
        if (tok.kind === "placeholder") {
          return (
            <mark
              key={idx}
              className="mx-0.5 rounded bg-sky-100 px-1 py-0.5 font-mono text-xs font-semibold text-sky-800 dark:bg-sky-950/90 dark:text-sky-300"
              title="Dynamic placeholder variable"
            >
              {tok.value}
            </mark>
          );
        }
        if (tok.kind === "brand") {
          return (
            <mark
              key={idx}
              className="mx-0.5 rounded bg-violet-100 px-1 py-0.5 font-semibold text-violet-800 dark:bg-violet-950/80 dark:text-violet-300"
              title="Protected brand entity"
            >
              {tok.value}
            </mark>
          );
        }
        if (tok.kind === "static_code") {
          return (
            <mark
              key={idx}
              className="mx-0.5 rounded bg-amber-100 px-1 py-0.5 font-mono text-xs font-semibold text-amber-800 dark:bg-amber-950/80 dark:text-amber-300"
              title="Protected static identifier"
            >
              {tok.value}
            </mark>
          );
        }
        return <React.Fragment key={idx}>{tok.value}</React.Fragment>;
      })}
    </span>
  );
};
