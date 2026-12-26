import React, { useState } from "react";
import type { ApiClient } from "../services/api";
import type { GlossaryTerm, Template, TemplateVersion, Translation } from "../types/api";

interface Props {
  api: ApiClient;
  selectedTemplate: Template | null;
  versions: TemplateVersion[];
  translations: Translation[];
  glossary: GlossaryTerm[];
  onRefreshTranslations: (key: string) => Promise<void>;
  onRefreshGlossary: () => Promise<void>;
  onStatus: (msg: string, isError?: boolean) => void;
}

export const ManagementPage: React.FC<Props> = ({
  api,
  selectedTemplate,
  versions,
  translations,
  glossary,
  onRefreshTranslations,
  onRefreshGlossary,
  onStatus,
}) => {
  const [term, setTerm] = useState("");
  const [category, setCategory] = useState("global");
  const [stems, setStems] = useState("");
  const [note, setNote] = useState("");

  async function handleAddGlossary(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api.createGlossaryTerm({
        source_term: term.trim(),
        category: category.trim() || "global",
        allowed_tamil_stems: stems
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        note: note.trim(),
      });
      setTerm("");
      setStems("");
      setNote("");
      await onRefreshGlossary();
      onStatus("Added glossary term.");
    } catch (err) {
      onStatus((err as Error).message, true);
    }
  }

  return (
    <div className="space-y-6">
      {selectedTemplate && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <h2 className="mb-3 text-base font-semibold text-sky-400">
              Translations Review ({selectedTemplate.template_key})
            </h2>
            <div className="space-y-3">
              {translations.map((tr) => (
                <div
                  key={tr.id}
                  className="rounded-lg border border-slate-800 bg-slate-950 p-3 text-sm space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-mono text-slate-300">
                      #{tr.id} · v{tr.source_version} · {tr.model_name}
                    </span>
                    <div className="flex gap-1.5">
                      <span className="rounded-full bg-slate-800 px-2 py-0.5">{tr.status}</span>
                      {tr.is_stale && (
                        <span className="rounded-full bg-rose-950 px-2 py-0.5 text-rose-300">
                          STALE
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="text-slate-100">{tr.translated_content}</div>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={async () => {
                        try {
                          await api.approveTranslation(tr.id);
                          await onRefreshTranslations(selectedTemplate.template_key);
                          onStatus(`Approved #${tr.id}.`);
                        } catch (err) {
                          onStatus((err as Error).message, true);
                        }
                      }}
                      className="rounded bg-emerald-700 px-2.5 py-1 text-xs font-semibold hover:bg-emerald-600"
                    >
                      Approve
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        try {
                          await api.rejectTranslation(tr.id);
                          await onRefreshTranslations(selectedTemplate.template_key);
                          onStatus(`Rejected #${tr.id}.`);
                        } catch (err) {
                          onStatus((err as Error).message, true);
                        }
                      }}
                      className="rounded bg-rose-700 px-2.5 py-1 text-xs font-semibold hover:bg-rose-600"
                    >
                      Reject
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <h2 className="mb-3 text-base font-semibold text-sky-400">English Version History</h2>
            <div className="space-y-2">
              {versions.map((v) => (
                <div
                  key={v.id}
                  className="rounded-lg border border-slate-800 bg-slate-950 p-3 text-sm"
                >
                  <div className="text-xs font-semibold text-sky-300">v{v.version_number}</div>
                  {v.subject && <div className="text-xs text-slate-300">Subject: {v.subject}</div>}
                  <div className="mt-1 text-slate-200">{v.content}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-4">
        <h2 className="text-base font-semibold text-sky-400">Glossary Terms ({glossary.length})</h2>
        <form onSubmit={handleAddGlossary} className="grid grid-cols-1 gap-2 sm:grid-cols-5">
          <input
            className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-sm"
            placeholder="English term"
            value={term}
            onChange={(e) => setTerm(e.target.value)}
            required
          />
          <input
            className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-sm"
            placeholder="Category (global)"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
          />
          <input
            className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-sm sm:col-span-2"
            placeholder="Allowed Tamil stems (comma-separated)"
            value={stems}
            onChange={(e) => setStems(e.target.value)}
            required
          />
          <button
            type="submit"
            className="rounded bg-blue-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-blue-500"
          >
            Add Term
          </button>
        </form>
        <div className="space-y-2">
          {glossary.map((g) => (
            <div
              key={g.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-sm"
            >
              <div>
                <span className="font-semibold text-slate-100">{g.source_term}</span>{" "}
                <span className="text-xs text-sky-400">[{g.category}]</span>
                <div className="text-xs text-slate-400">
                  Stems: {g.allowed_tamil_stems.join(", ")}
                </div>
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => api.toggleGlossaryTerm(g.id, !g.is_active).then(onRefreshGlossary)}
                  className="rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs"
                >
                  {g.is_active ? "Active" : "Paused"}
                </button>
                <button
                  type="button"
                  onClick={() => api.deleteGlossaryTerm(g.id).then(onRefreshGlossary)}
                  className="rounded bg-rose-700 px-2.5 py-1 text-xs"
                >
                  Delete
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
