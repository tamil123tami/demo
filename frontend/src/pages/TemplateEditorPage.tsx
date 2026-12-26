import React, { useEffect, useState } from "react";
import { HighlightedText } from "../components/HighlightedText";
import { TranslationStatusBadge } from "../components/StatusBadges";
import type { ApiClient } from "../services/api";
import type {
  GlossaryTerm,
  Template,
  ToneType,
  Translation,
  ValidationResult,
} from "../types/api";
import { extractPlaceholders, extractStaticCodes } from "../utils/placeholders";

interface Props {
  api: ApiClient;
  templates: Template[];
  selectedTemplate: Template | null;
  translations: Translation[];
  glossary: GlossaryTerm[];
  onSelectTemplate: (tpl: Template) => Promise<void>;
  onTemplateSaved: (tpl: Template) => Promise<void>;
  onRefreshTranslations: (key: string) => Promise<void>;
  onStatus: (msg: string, isError?: boolean) => void;
}

export const TemplateEditorPage: React.FC<Props> = ({
  api,
  templates,
  selectedTemplate,
  translations,
  glossary,
  onSelectTemplate,
  onTemplateSaved,
  onRefreshTranslations,
  onStatus,
}) => {
  const [editCategory, setEditCategory] = useState("general");
  const [editSubject, setEditSubject] = useState("");
  const [editContent, setEditContent] = useState("");
  const [editTone, setEditTone] = useState<ToneType>("neutral");
  const [editNotifType, setEditNotifType] = useState("general");
  const [editDesc, setEditDesc] = useState("");
  const [editBrands, setEditBrands] = useState("");
  const [inlineGlossaryText, setInlineGlossaryText] = useState("");
  const [useTm, setUseTm] = useState(true);
  const [strategy, setStrategy] = useState<"opaque" | "hinted">("opaque");

  const [activeTranslationId, setActiveTranslationId] = useState<number | null>(null);
  const [editTamilSubject, setEditTamilSubject] = useState("");
  const [editTamil, setEditTamil] = useState("");
  const [liveValidation, setLiveValidation] = useState<ValidationResult | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);

  const selectedTranslation =
    translations.find((t) => t.id === activeTranslationId) ?? translations[0] ?? null;

  useEffect(() => {
    if (selectedTemplate) {
      setEditCategory(selectedTemplate.category || "general");
      setEditSubject(selectedTemplate.subject || "");
      setEditContent(selectedTemplate.content);
      setEditTone(selectedTemplate.tone || "neutral");
      setEditNotifType(selectedTemplate.notification_type || "general");
      setEditDesc(selectedTemplate.context_description || "");
      setEditBrands((selectedTemplate.brand_names || []).join(", "));
      setLiveValidation(null);
    }
  }, [selectedTemplate]);

  useEffect(() => {
    if (selectedTranslation) {
      setActiveTranslationId(selectedTranslation.id);
      setEditTamilSubject(selectedTranslation.translated_subject || "");
      setEditTamil(selectedTranslation.translated_content || "");
      setLiveValidation(null);
    } else {
      setEditTamilSubject("");
      setEditTamil("");
    }
  }, [selectedTranslation?.id, selectedTranslation?.translated_content, selectedTranslation?.translated_subject]);

  const parsedBrands = editBrands
    .split(",")
    .map((b) => b.trim())
    .filter(Boolean);
  const detectedVars = extractPlaceholders(`${editSubject}\n${editContent}`);
  const detectedCodes = extractStaticCodes(`${editSubject}\n${editContent}`);

  const matchingGlossary = glossary.filter(
    (g) =>
      g.is_active &&
      (g.category === "global" || g.category === editCategory.trim().toLowerCase())
  );

  function parseInlineGlossary(): Record<string, string[]> {
    const out: Record<string, string[]> = {};
    for (const line of inlineGlossaryText.split("\n")) {
      const trimmed = line.trim();
      if (!trimmed || !trimmed.includes("=")) continue;
      const [term, stems] = trimmed.split("=", 2);
      const list = stems
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      if (term.trim() && list.length > 0) {
        out[term.trim()] = list;
      }
    }
    return out;
  }

  async function handleUpdateSource() {
    if (!selectedTemplate) return;
    setBusyAction("save-source");
    try {
      const updated = await api.updateTemplate(selectedTemplate.template_key, {
        category: editCategory.trim() || "general",
        subject: editSubject.trim(),
        content: editContent,
        tone: editTone,
        notification_type: editNotifType.trim() || "general",
        context_description: editDesc.trim(),
        brand_names: parsedBrands,
      });
      await onTemplateSaved(updated);
      onStatus(`Saved source v${updated.current_version}. Older translations marked stale if text changed.`);
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setBusyAction(null);
    }
  }

  async function handleTranslate() {
    if (!selectedTemplate) return;
    setBusyAction("translate");
    try {
      const inlineGl = parseInlineGlossary();
      const tr = await api.translateTemplate(selectedTemplate.template_key, {
        channel: selectedTemplate.channel,
        strategy,
        use_tm: useTm,
        context: {
          category: editCategory.trim() || selectedTemplate.category,
          notification_type: editNotifType.trim() || "general",
          tone: editTone,
          description: editDesc.trim(),
          glossary: Object.keys(inlineGl).length ? inlineGl : undefined,
        },
      });
      setActiveTranslationId(tr.id);
      await onRefreshTranslations(selectedTemplate.template_key);
      onStatus(
        tr.tm_hit
          ? `Reused Translation Memory match as #${tr.id} (pending_review).`
          : `Generated translation #${tr.id} (pending_review — human verification required).`
      );
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setBusyAction(null);
    }
  }

  async function handleEnqueueJob() {
    if (!selectedTemplate) return;
    setBusyAction("async");
    try {
      const job = await api.enqueueTranslationJob(selectedTemplate.template_key, {
        channel: selectedTemplate.channel,
        use_tm: useTm,
      });
      onStatus(`Queued async job #${job.id} (${job.status}). Check Async Jobs page for results.`);
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setBusyAction(null);
    }
  }

  async function handleSaveTamilEdit() {
    if (!selectedTemplate || !selectedTranslation) return;
    setBusyAction("edit-ta");
    try {
      await api.editTranslation(selectedTranslation.id, {
        translated_content: editTamil,
        translated_subject: editTamilSubject,
        actor: "react_editor",
      });
      setLiveValidation(null);
      await onRefreshTranslations(selectedTemplate.template_key);
      onStatus("Saved Tamil edit and reran deterministic validation (pending_review).");
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setBusyAction(null);
    }
  }

  async function handleValidateDraft() {
    if (!selectedTemplate) return;
    setBusyAction("validate-draft");
    try {
      const res = await api.validateStandalone({
        source_content: editContent,
        translated_content: editTamil,
        source_subject: editSubject,
        translated_subject: editTamilSubject,
        category: editCategory.trim() || "general",
        notification_type: editNotifType.trim() || "general",
        tone: editTone,
        context_description: editDesc.trim(),
        channel: selectedTemplate.channel,
        brand_names: parsedBrands,
        sample_vars: selectedTemplate.sample_vars,
        glossary: parseInlineGlossary(),
      });
      setLiveValidation(res);
      onStatus(
        res.passed
          ? "Draft passed deterministic checks (linguistic quality still requires human review)."
          : `Draft failed ${res.errors.length} deterministic check(s).`,
        !res.passed
      );
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setBusyAction(null);
    }
  }

  async function handleApprove() {
    if (!selectedTemplate || !selectedTranslation) return;
    setBusyAction("approve");
    try {
      await api.approveTranslation(selectedTranslation.id, "react_reviewer");
      await onRefreshTranslations(selectedTemplate.template_key);
      onStatus(`Approved translation #${selectedTranslation.id} for runtime use.`);
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setBusyAction(null);
    }
  }

  async function handleReject() {
    if (!selectedTemplate || !selectedTranslation) return;
    setBusyAction("reject");
    try {
      await api.rejectTranslation(selectedTranslation.id, "react_reviewer");
      await onRefreshTranslations(selectedTemplate.template_key);
      onStatus(`Rejected translation #${selectedTranslation.id}.`);
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setBusyAction(null);
    }
  }

  const displayedErrors = liveValidation?.errors ?? selectedTranslation?.validation_errors ?? [];
  const displayedWarnings = liveValidation?.warnings ?? selectedTranslation?.validation_warnings ?? [];
  const canApprove =
    Boolean(selectedTranslation) &&
    !selectedTranslation?.is_stale &&
    (selectedTranslation?.validation_errors.length ?? 1) === 0 &&
    Boolean(selectedTranslation?.validation_passed);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100">
            Translation Editor
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Side-by-side English source and Tamil review with live token highlighting &amp; deterministic validation.
          </p>
        </div>
        <select
          aria-label="Select template to edit"
          value={selectedTemplate?.template_key ?? ""}
          onChange={(e) => {
            const tpl = templates.find((t) => t.template_key === e.target.value);
            if (tpl) void onSelectTemplate(tpl);
          }}
          className="min-w-64 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
        >
          <option value="">Select template...</option>
          {templates.map((t) => (
            <option key={t.id} value={t.template_key}>
              {t.template_key} ({t.channel} · v{t.current_version})
            </option>
          ))}
        </select>
      </div>

      {!selectedTemplate ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900/70 dark:text-slate-400">
          Select a template above (or create one on the Templates page) to open the Translation Editor.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* LEFT: English Source + Context + Token Inspection */}
          <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-slate-900 dark:text-sky-400">
                English Source &amp; Context (v{selectedTemplate.current_version})
              </h3>
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold uppercase text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                {selectedTemplate.channel}
              </span>
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs text-slate-500 dark:text-slate-400">
                  Category
                </label>
                <input
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
                  value={editCategory}
                  onChange={(e) => setEditCategory(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-500 dark:text-slate-400">
                  Tone
                </label>
                <select
                  aria-label="Notification tone"
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
                  value={editTone}
                  onChange={(e) => setEditTone(e.target.value as ToneType)}
                >
                  <option value="neutral">neutral</option>
                  <option value="formal">formal</option>
                  <option value="friendly">friendly</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-500 dark:text-slate-400">
                  Type
                </label>
                <input
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
                  value={editNotifType}
                  onChange={(e) => setEditNotifType(e.target.value)}
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <input
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
                placeholder="Context description (e.g. Refund confirmation)"
                value={editDesc}
                onChange={(e) => setEditDesc(e.target.value)}
              />
              <input
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
                placeholder="Protected brands (comma-separated)"
                value={editBrands}
                onChange={(e) => setEditBrands(e.target.value)}
              />
            </div>

            <input
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
              placeholder="Push Title / Email Subject (optional)"
              value={editSubject}
              onChange={(e) => setEditSubject(e.target.value)}
            />
            <textarea
              aria-label="English source content"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              rows={4}
              value={editContent}
              onChange={(e) => setEditContent(e.target.value)}
            />

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm dark:border-slate-800 dark:bg-slate-950">
              <div className="mb-1 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
                <span>Token Highlight View (Placeholders · Brands · Static Codes)</span>
                <span className="font-mono">
                  {detectedVars.length} vars · {detectedCodes.length} codes
                </span>
              </div>
              {editSubject && (
                <div className="mb-1 text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Subject: <HighlightedText text={editSubject} brandNames={parsedBrands} />
                </div>
              )}
              <HighlightedText text={editContent} brandNames={parsedBrands} />
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-950">
              <div className="font-semibold text-slate-700 dark:text-slate-300">
                Glossary Awareness ({matchingGlossary.length} active rule(s) for {editCategory || "global"})
              </div>
              {matchingGlossary.length === 0 ? (
                <div className="mt-1 text-slate-500 dark:text-slate-400">
                  No active project glossary terms apply to this category.
                </div>
              ) : (
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {matchingGlossary.map((g) => (
                    <span
                      key={g.id}
                      className="rounded border border-teal-200 bg-teal-50 px-2 py-0.5 text-teal-800 dark:border-teal-800 dark:bg-teal-950/60 dark:text-teal-300"
                    >
                      {g.source_term} → {g.allowed_tamil_stems.join(" / ")}
                    </span>
                  ))}
                </div>
              )}
              <textarea
                rows={2}
                placeholder="Optional per-request glossary overrides (one per line: term=stem1,stem2)"
                value={inlineGlossaryText}
                onChange={(e) => setInlineGlossaryText(e.target.value)}
                className="mt-2 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
              />
            </div>

            <button
              type="button"
              disabled={busyAction !== null}
              onClick={() => void handleUpdateSource()}
              className="rounded-lg border border-slate-300 bg-slate-100 px-3.5 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-200 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              {busyAction === "save-source" ? "Saving..." : "Update Source & Context"}
            </button>
          </div>

          {/* RIGHT: Tamil Translation, Highlighting, Validation & Review */}
          <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <h3 className="text-base font-semibold text-slate-900 dark:text-sky-400">
                  Tamil Translation
                </h3>
                {selectedTranslation && (
                  <TranslationStatusBadge
                    status={selectedTranslation.status}
                    isStale={selectedTranslation.is_stale}
                    validationPassed={selectedTranslation.validation_passed}
                  />
                )}
              </div>

              {translations.length > 0 && (
                <select
                  aria-label="Select translation version"
                  value={selectedTranslation?.id ?? ""}
                  onChange={(e) => setActiveTranslationId(Number(e.target.value))}
                  className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
                >
                  {translations.map((tr) => (
                    <option key={tr.id} value={tr.id}>
                      #{tr.id} (v{tr.source_version} · {tr.status})
                    </option>
                  ))}
                </select>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950">
              <label className="flex items-center gap-1.5 text-xs font-medium text-slate-700 dark:text-slate-300">
                <input
                  type="checkbox"
                  checked={useTm}
                  onChange={(e) => setUseTm(e.target.checked)}
                />
                Use TM
              </label>
              <select
                aria-label="Masking strategy"
                value={strategy}
                onChange={(e) => setStrategy(e.target.value as "opaque" | "hinted")}
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-900"
              >
                <option value="opaque">opaque tags</option>
                <option value="hinted">hinted tags</option>
              </select>
              <button
                type="button"
                disabled={busyAction !== null}
                onClick={() => void handleTranslate()}
                className="rounded-lg bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
              >
                {busyAction === "translate" ? "Translating..." : "Translate to Tamil"}
              </button>
              <button
                type="button"
                disabled={busyAction !== null}
                onClick={() => void handleEnqueueJob()}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              >
                Run Async Job
              </button>
            </div>

            <input
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
              placeholder="Tamil Push Title / Email Subject"
              value={editTamilSubject}
              onChange={(e) => setEditTamilSubject(e.target.value)}
            />
            <textarea
              aria-label="Tamil translation content"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              rows={4}
              placeholder="Generate or enter Tamil translation here..."
              value={editTamil}
              onChange={(e) => setEditTamil(e.target.value)}
            />

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm dark:border-slate-800 dark:bg-slate-950">
              <div className="mb-1 text-xs text-slate-500 dark:text-slate-400">
                Tamil Token Highlight View
              </div>
              <HighlightedText text={editTamil} brandNames={parsedBrands} />
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busyAction !== null || !editTamil.trim()}
                onClick={() => void handleValidateDraft()}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              >
                Validate Draft
              </button>
              {selectedTranslation && (
                <>
                  <button
                    type="button"
                    disabled={busyAction !== null || !editTamil.trim()}
                    onClick={() => void handleSaveTamilEdit()}
                    className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-700 disabled:opacity-50 dark:bg-slate-700"
                  >
                    Save Edit &amp; Revalidate
                  </button>
                  <button
                    type="button"
                    disabled={busyAction !== null || !canApprove}
                    title={
                      canApprove
                        ? "Approve translation for runtime delivery"
                        : "Resolve validation errors and ensure translation is non-stale before approval"
                    }
                    onClick={() => void handleApprove()}
                    className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-45"
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    disabled={busyAction !== null}
                    onClick={() => void handleReject()}
                    className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-50"
                  >
                    Reject
                  </button>
                </>
              )}
            </div>

            {/* Deterministic validation panel */}
            <div className="space-y-2 border-t border-slate-200 pt-3 dark:border-slate-800">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-700 dark:text-slate-300">
                  Validation Results ({displayedErrors.length} errors, {displayedWarnings.length} warnings)
                </span>
                <span className="text-slate-500 dark:text-slate-400">
                  Human review required before runtime approval
                </span>
              </div>
              {displayedErrors.map((err, idx) => (
                <div
                  key={idx}
                  className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800 dark:border-rose-500/40 dark:bg-rose-950/40 dark:text-rose-200"
                >
                  <strong>ERROR [{err.code}]:</strong> {err.message}
                </div>
              ))}
              {displayedWarnings.map((w, idx) => (
                <div
                  key={idx}
                  className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-500/40 dark:bg-amber-950/40 dark:text-amber-200"
                >
                  <strong>WARNING [{w.code}]:</strong> {w.message}
                </div>
              ))}
              {selectedTranslation && displayedErrors.length === 0 && displayedWarnings.length === 0 && (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800 dark:border-emerald-700/40 dark:bg-emerald-950/40 dark:text-emerald-300">
                  Deterministic checks passed (linguistic quality must still be reviewed by a human).
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
