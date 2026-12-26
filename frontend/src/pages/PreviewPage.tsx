import React, { useEffect, useState } from "react";
import { TranslationStatusBadge } from "../components/StatusBadges";
import type { ApiClient } from "../services/api";
import type {
  PreviewResponse,
  RuntimeFetchResponse,
  Template,
  Translation,
} from "../types/api";
import { extractPlaceholders } from "../utils/placeholders";

interface Props {
  api: ApiClient;
  templates: Template[];
  selectedTemplate: Template | null;
  translations: Translation[];
  onSelectTemplate: (tpl: Template) => Promise<void>;
  onStatus: (msg: string, isError?: boolean) => void;
}

export const PreviewPage: React.FC<Props> = ({
  api,
  templates,
  selectedTemplate,
  translations,
  onSelectTemplate,
  onStatus,
}) => {
  const [vars, setVars] = useState<Record<string, string>>({});
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [runtimeRes, setRuntimeRes] = useState<RuntimeFetchResponse | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (selectedTemplate) {
      setVars(
        Object.fromEntries(
          Object.entries(selectedTemplate.sample_vars || {}).map(([k, v]) => [k, String(v)])
        )
      );
      setPreview(null);
      setRuntimeRes(null);
    }
  }, [selectedTemplate]);

  const varNames = selectedTemplate
    ? extractPlaceholders(`${selectedTemplate.subject || ""}\n${selectedTemplate.content}`)
    : [];

  async function handleRender() {
    if (!selectedTemplate) return;
    setBusy(true);
    try {
      const res = await api.previewTemplate(selectedTemplate.template_key, {
        sample_vars: vars,
        translation_id: translations[0]?.id ?? null,
      });
      setPreview(res);
      onStatus("Rendered channel preview.");
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setBusy(false);
    }
  }

  async function handleRuntimeTest() {
    if (!selectedTemplate) return;
    setBusy(true);
    try {
      const res = await api.fetchRuntime(selectedTemplate.template_key, {
        variables: vars,
        channel: selectedTemplate.channel,
      });
      setRuntimeRes(res);
      onStatus(`Fetched approved runtime translation #${res.translation_id}.`);
    } catch (err) {
      setRuntimeRes(null);
      onStatus((err as Error).message, true);
    } finally {
      setBusy(false);
    }
  }

  const borderClass =
    selectedTemplate?.channel === "push"
      ? "border-l-4 border-l-sky-500"
      : selectedTemplate?.channel === "email"
      ? "border-l-4 border-l-emerald-500"
      : "border-l-4 border-l-amber-500";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100">
            Notification Preview &amp; Runtime Check
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Inspect SMS UCS-2 parts (70/67 chars), Push cards, Email formatting, and strict approved runtime delivery.
          </p>
        </div>
        <select
          aria-label="Select template for preview"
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
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900/70 dark:text-slate-400">
          Select a template above to render channel cards and test runtime output.
        </div>
      ) : (
        <>
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-base font-semibold text-slate-900 dark:text-sky-400">
                Sample Variables — {selectedTemplate.template_key} ({selectedTemplate.channel})
              </h3>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleRender()}
                  className="rounded-lg bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
                >
                  Render Side-by-Side
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleRuntimeTest()}
                  className="rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                >
                  Fetch Production Runtime
                </button>
              </div>
            </div>

            {varNames.length === 0 ? (
              <p className="text-xs text-slate-500 dark:text-slate-400">
                No dynamic placeholders detected in this template.
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                {varNames.map((name) => (
                  <div key={name}>
                    <label className="block text-xs font-medium text-slate-600 dark:text-slate-400">
                      {name}
                    </label>
                    <input
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
                      value={vars[name] ?? ""}
                      onChange={(e) => setVars({ ...vars, [name]: e.target.value })}
                      placeholder={`Value for ${name}`}
                    />
                  </div>
                ))}
              </div>
            )}
          </div>

          {preview && (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div
                className={`rounded-xl border border-slate-200 bg-white p-4 shadow-2xs dark:border-slate-800 dark:bg-slate-900/80 ${borderClass}`}
              >
                <div className="mb-2 flex justify-between text-xs uppercase text-slate-500 dark:text-slate-400">
                  <span>{preview.channel} · English</span>
                  <span>v{preview.source_version}</span>
                </div>
                {(preview.channel === "push" || preview.channel === "email") && (
                  <div className="mb-1.5 font-semibold text-slate-900 dark:text-slate-100">
                    {preview.channel === "email" ? "Subject: " : ""}
                    {preview.rendered_english_subject || "(no title/subject)"}
                  </div>
                )}
                <div className="whitespace-pre-wrap text-sm text-slate-700 dark:text-slate-200">
                  {preview.rendered_english}
                </div>
              </div>

              <div
                className={`rounded-xl border border-slate-200 bg-white p-4 shadow-2xs dark:border-slate-800 dark:bg-slate-900/80 ${borderClass}`}
              >
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
                  <TranslationStatusBadge
                    status={preview.status}
                    isStale={preview.is_stale}
                    validationPassed={preview.validation_passed}
                  />
                  <span>
                    {preview.sms_parts !== null
                      ? `${preview.char_count} / 70 chars · ${preview.sms_parts} SMS part(s)`
                      : `${preview.subject_char_count}${preview.subject_limit ? `/${preview.subject_limit}` : ""} subj · ${preview.char_count}${preview.body_limit ? `/${preview.body_limit}` : ""} body`}
                  </span>
                </div>
                {(preview.channel === "push" || preview.channel === "email") && (
                  <div className="mb-1.5 font-semibold text-slate-900 dark:text-slate-100">
                    {preview.channel === "email" ? "Subject: " : ""}
                    {preview.rendered_tamil_subject || "(no title/subject)"}
                  </div>
                )}
                <div className="whitespace-pre-wrap text-sm text-slate-900 dark:text-slate-100">
                  {preview.rendered_tamil}
                </div>
              </div>
            </div>
          )}

          {runtimeRes && (
            <div className="rounded-xl border border-emerald-300 bg-emerald-50 p-4 text-sm dark:border-emerald-700/50 dark:bg-emerald-950/30">
              <div className="mb-1 text-xs font-semibold uppercase text-emerald-800 dark:text-emerald-300">
                Production Runtime Response (Translation #{runtimeRes.translation_id} · v
                {runtimeRes.source_version})
              </div>
              {runtimeRes.rendered_subject && (
                <div className="mb-1 font-semibold">{runtimeRes.rendered_subject}</div>
              )}
              <div className="whitespace-pre-wrap">{runtimeRes.rendered_content}</div>
            </div>
          )}
        </>
      )}
    </div>
  );
};
