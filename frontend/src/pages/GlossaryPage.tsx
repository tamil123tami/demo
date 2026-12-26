import React, { useState } from "react";
import { ConfirmDialog } from "../components/ConfirmDialog";
import type { ApiClient } from "../services/api";
import type { GlossaryTerm } from "../types/api";

interface Props {
  api: ApiClient;
  glossary: GlossaryTerm[];
  onRefreshGlossary: () => Promise<void>;
  onStatus: (msg: string, isError?: boolean) => void;
}

export const GlossaryPage: React.FC<Props> = ({
  api,
  glossary,
  onRefreshGlossary,
  onStatus,
}) => {
  const [filterCategory, setFilterCategory] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [activeOnly, setActiveOnly] = useState(false);

  const [term, setTerm] = useState("");
  const [category, setCategory] = useState("global");
  const [stems, setStems] = useState("");
  const [preferredTamil, setPreferredTamil] = useState("");
  const [note, setNote] = useState("");

  const [editingId, setEditingId] = useState<number | null>(null);
  const [editTerm, setEditTerm] = useState("");
  const [editCategory, setEditCategory] = useState("global");
  const [editStems, setEditStems] = useState("");
  const [editPreferred, setEditPreferred] = useState("");
  const [editNote, setEditNote] = useState("");

  const [confirmDelete, setConfirmDelete] = useState<GlossaryTerm | null>(null);
  const [busyDelete, setBusyDelete] = useState(false);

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
        preferred_tamil: preferredTamil.trim() || null,
        note: note.trim(),
      });
      setTerm("");
      setStems("");
      setPreferredTamil("");
      setNote("");
      await onRefreshGlossary();
      onStatus(
        "Added glossary term. Affected translations in this project were automatically revalidated."
      );
    } catch (err) {
      onStatus((err as Error).message, true);
    }
  }

  function startEdit(g: GlossaryTerm) {
    setEditingId(g.id);
    setEditTerm(g.source_term);
    setEditCategory(g.category);
    setEditStems(g.allowed_tamil_stems.join(", "));
    setEditPreferred(g.preferred_tamil || "");
    setEditNote(g.note || "");
  }

  async function handleSaveEdit(termId: number) {
    try {
      await api.updateGlossaryTerm(termId, {
        source_term: editTerm.trim(),
        category: editCategory.trim() || "global",
        allowed_tamil_stems: editStems
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        preferred_tamil: editPreferred.trim() || null,
        note: editNote.trim(),
      });
      setEditingId(null);
      await onRefreshGlossary();
      onStatus(
        "Updated glossary term. Any previously approved translations violating new stems were demoted to pending_review."
      );
    } catch (err) {
      onStatus((err as Error).message, true);
    }
  }

  async function handleToggle(g: GlossaryTerm) {
    try {
      await api.updateGlossaryTerm(g.id, { is_active: !g.is_active });
      await onRefreshGlossary();
      onStatus(
        `${g.is_active ? "Paused" : "Activated"} glossary term '${g.source_term}' and revalidated affected project translations.`
      );
    } catch (err) {
      onStatus((err as Error).message, true);
    }
  }

  async function handleConfirmDelete() {
    if (!confirmDelete) return;
    setBusyDelete(true);
    try {
      await api.deleteGlossaryTerm(confirmDelete.id);
      setConfirmDelete(null);
      await onRefreshGlossary();
      onStatus(
        `Deleted glossary term '${confirmDelete.source_term}' and revalidated affected project translations.`
      );
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setBusyDelete(false);
    }
  }

  const displayed = glossary.filter((g) => {
    if (filterCategory.trim() && g.category !== filterCategory.trim().toLowerCase()) return false;
    if (activeOnly && !g.is_active) return false;
    if (searchTerm.trim()) {
      const q = searchTerm.trim().toLowerCase();
      if (
        !g.source_term.toLowerCase().includes(q) &&
        !(g.preferred_tamil || "").toLowerCase().includes(q) &&
        !g.note.toLowerCase().includes(q)
      ) {
        return false;
      }
    }
    return true;
  });

  const categories = Array.from(new Set(glossary.map((g) => g.category))).sort();

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100">
          Domain Glossary Management
        </h2>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Manage suffix-tolerant Tamil terminology stems per domain category within your active project.
        </p>
      </div>

      <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900 dark:border-amber-700/50 dark:bg-amber-950/40 dark:text-amber-200">
        <strong>Revalidation policy:</strong> Creating, editing, pausing, or deleting glossary rules automatically
        revalidates translations in matching categories (or all categories for <code className="font-mono">global</code>)
        and returns violated <code className="font-mono">approved</code> translations to{" "}
        <code className="font-mono">pending_review</code>.
      </div>

      <form
        onSubmit={handleAddGlossary}
        className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70"
      >
        <h3 className="text-base font-semibold text-slate-900 dark:text-sky-400">
          Add Glossary Rule
        </h3>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-5">
          <input
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
            placeholder="English source term"
            value={term}
            onChange={(e) => setTerm(e.target.value)}
            required
          />
          <input
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
            placeholder="Category (global)"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
          />
          <input
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950 sm:col-span-2"
            placeholder="Allowed Tamil stems (comma-separated)"
            value={stems}
            onChange={(e) => setStems(e.target.value)}
            required
          />
          <input
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
            placeholder="Preferred Tamil (optional)"
            value={preferredTamil}
            onChange={(e) => setPreferredTamil(e.target.value)}
          />
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            className="min-w-64 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
            placeholder="Translator guidance note (optional)"
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
          <button
            type="submit"
            className="rounded-lg bg-blue-600 px-4 py-1.5 text-sm font-semibold text-white hover:bg-blue-500"
          >
            Add Term
          </button>
        </div>
      </form>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-base font-semibold text-slate-900 dark:text-sky-400">
            Glossary Terms ({displayed.length})
          </h3>
          <div className="flex flex-wrap items-center gap-2">
            <input
              placeholder="Search term..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
            <select
              aria-label="Filter glossary category"
              value={filterCategory}
              onChange={(e) => setFilterCategory(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="">All categories</option>
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
            <label className="flex items-center gap-1.5 text-xs text-slate-700 dark:text-slate-300">
              <input
                type="checkbox"
                checked={activeOnly}
                onChange={(e) => setActiveOnly(e.target.checked)}
              />
              Active only
            </label>
          </div>
        </div>

        {displayed.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500 dark:border-slate-700 dark:text-slate-400">
            No glossary terms found matching the current filters.
          </div>
        ) : (
          <div className="space-y-2.5">
            {displayed.map((g) => (
              <div
                key={g.id}
                className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-sm dark:border-slate-800 dark:bg-slate-950"
              >
                {editingId === g.id ? (
                  <div className="space-y-2">
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
                      <input
                        aria-label="Edit source term"
                        className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-900"
                        value={editTerm}
                        onChange={(e) => setEditTerm(e.target.value)}
                      />
                      <input
                        aria-label="Edit category"
                        className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-900"
                        value={editCategory}
                        onChange={(e) => setEditCategory(e.target.value)}
                      />
                      <input
                        aria-label="Edit Tamil stems"
                        className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-900 sm:col-span-2"
                        value={editStems}
                        onChange={(e) => setEditStems(e.target.value)}
                      />
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <input
                        aria-label="Edit preferred Tamil"
                        className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-900"
                        placeholder="Preferred Tamil"
                        value={editPreferred}
                        onChange={(e) => setEditPreferred(e.target.value)}
                      />
                      <input
                        aria-label="Edit note"
                        className="flex-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-900"
                        placeholder="Note"
                        value={editNote}
                        onChange={(e) => setEditNote(e.target.value)}
                      />
                      <button
                        type="button"
                        onClick={() => void handleSaveEdit(g.id)}
                        className="rounded bg-emerald-600 px-3 py-1 text-xs font-semibold text-white"
                      >
                        Save Term
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="rounded border border-slate-300 px-2.5 py-1 text-xs dark:border-slate-700"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-slate-900 dark:text-slate-100">
                          {g.source_term}
                        </span>
                        <span className="rounded bg-sky-100 px-2 py-0.5 text-xs font-semibold text-sky-800 dark:bg-sky-950 dark:text-sky-300">
                          {g.category}
                        </span>
                        {g.preferred_tamil && (
                          <span className="text-xs font-medium text-emerald-700 dark:text-emerald-300">
                            Preferred: {g.preferred_tamil}
                          </span>
                        )}
                      </div>
                      <div className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                        Allowed stems: {g.allowed_tamil_stems.join(", ")}
                        {g.note ? ` · ${g.note}` : ""}
                      </div>
                    </div>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => startEdit(g)}
                        className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleToggle(g)}
                        className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                      >
                        {g.is_active ? "Active" : "Paused"}
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDelete(g)}
                        className="rounded bg-rose-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-rose-500"
                      >
                        Delete
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      <ConfirmDialog
        open={confirmDelete !== null}
        title={`Delete glossary rule '${confirmDelete?.source_term}'?`}
        description="Deleting this rule will immediately revalidate affected translations in this project."
        confirmLabel="Delete Term"
        busy={busyDelete}
        onConfirm={() => void handleConfirmDelete()}
        onCancel={() => setConfirmDelete(null)}
      />
    </div>
  );
};
