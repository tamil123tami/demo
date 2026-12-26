import React, { useState } from "react";
import type { ApiClient } from "../services/api";
import type { ChannelType, TranslationMemoryMatch } from "../types/api";

interface Props {
  api: ApiClient;
  activeProjectKey?: string;
  onStatus: (msg: string, isError?: boolean) => void;
}

export const MemoryPage: React.FC<Props> = ({
  api,
  activeProjectKey,
  onStatus,
}) => {
  const [sourceContent, setSourceContent] = useState("");
  const [sourceSubject, setSourceSubject] = useState("");
  const [category, setCategory] = useState("");
  const [channel, setChannel] = useState<"" | ChannelType>("");
  const [minSimilarity, setMinSimilarity] = useState("0.60");
  const [matches, setMatches] = useState<TranslationMemoryMatch[]>([]);
  const [searched, setSearched] = useState(false);
  const [loading, setLoading] = useState(false);
  const [copiedId, setCopiedId] = useState<number | null>(null);

  async function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    if (!sourceContent.trim()) return;
    setLoading(true);
    try {
      const parsedMin = Number(minSimilarity);
      const res = await api.searchTranslationMemory({
        source_content: sourceContent,
        source_subject: sourceSubject.trim(),
        category: category.trim() || undefined,
        channel: channel || undefined,
        min_similarity: Number.isFinite(parsedMin) ? Math.max(0, Math.min(1, parsedMin)) : 0.6,
        limit: 10,
      });
      setMatches(res);
      setSearched(true);
      onStatus(`Found ${res.length} approved Translation Memory match(es) in project '${activeProjectKey ?? "default"}'.`);
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setLoading(false);
    }
  }

  async function handleCopyTamil(match: TranslationMemoryMatch) {
    try {
      await navigator.clipboard?.writeText(match.translated_content);
      setCopiedId(match.source_translation_id);
    } catch {
      setCopiedId(null);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100">
          Translation Memory Explorer
        </h2>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Searches strictly within approved translations of active workspace{" "}
          <span className="font-mono font-semibold text-sky-700 dark:text-sky-300">
            {activeProjectKey ?? "default"}
          </span>{" "}
          (antonym, negation, placeholder, and brand parity guards enforced server-side).
        </p>
      </div>

      <form
        onSubmit={handleSearch}
        className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70"
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <input
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950 sm:col-span-2"
            placeholder="Optional Push Title / Email Subject"
            value={sourceSubject}
            onChange={(e) => setSourceSubject(e.target.value)}
          />
          <input
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
            placeholder="Category hint (optional)"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
          />
          <div className="flex gap-2">
            <select
              aria-label="TM channel hint"
              value={channel}
              onChange={(e) => setChannel(e.target.value as "" | ChannelType)}
              className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="">Any channel</option>
              <option value="sms">sms</option>
              <option value="push">push</option>
              <option value="email">email</option>
            </select>
            <input
              aria-label="Minimum similarity"
              type="number"
              min="0"
              max="1"
              step="0.05"
              value={minSimilarity}
              onChange={(e) => setMinSimilarity(e.target.value)}
              className="w-20 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
              title="Min similarity (0.0 - 1.0)"
            />
          </div>
        </div>
        <textarea
          aria-label="English source query"
          rows={3}
          required
          placeholder="Enter English notification text to search exact or fuzzy approved matches..."
          value={sourceContent}
          onChange={(e) => setSourceContent(e.target.value)}
          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
        />
        <button
          type="submit"
          disabled={loading}
          className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
        >
          {loading ? "Searching..." : "Search Project Translation Memory"}
        </button>
      </form>

      {searched && matches.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900/70 dark:text-slate-400">
          No eligible approved matches found in this project above the similarity threshold.
        </div>
      ) : (
        <div className="space-y-3">
          {matches.map((m) => (
            <div
              key={m.source_translation_id}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70 space-y-2.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-full px-2.5 py-0.5 font-semibold ${
                      m.match_type === "exact"
                        ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                        : "bg-sky-100 text-sky-800 dark:bg-sky-950 dark:text-sky-300"
                    }`}
                  >
                    {m.match_type.toUpperCase()} · {Math.round(m.similarity * 100)}%
                  </span>
                  <span className="font-mono font-semibold text-slate-700 dark:text-slate-300">
                    {m.source_template_key} (v{m.source_version})
                  </span>
                  {m.same_category && (
                    <span className="rounded bg-indigo-100 px-2 py-0.5 text-indigo-800 dark:bg-indigo-950 dark:text-indigo-300">
                      same category
                    </span>
                  )}
                  {m.same_channel && (
                    <span className="rounded bg-teal-100 px-2 py-0.5 text-teal-800 dark:bg-teal-950 dark:text-teal-300">
                      same channel
                    </span>
                  )}
                  <span className="text-slate-500 dark:text-slate-400">
                    model: {m.original_model_name}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => void handleCopyTamil(m)}
                  className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                >
                  {copiedId === m.source_translation_id ? "Copied!" : "Copy Tamil"}
                </button>
              </div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2 text-sm">
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950">
                  <div className="mb-1 text-[11px] font-semibold uppercase text-slate-500">English</div>
                  {m.source_english}
                </div>
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950">
                  <div className="mb-1 text-[11px] font-semibold uppercase text-slate-500">
                    Approved Tamil
                  </div>
                  {m.translated_content}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
