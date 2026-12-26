import React, { useEffect, useState } from "react";
import type { ApiClient } from "../services/api";
import type { PreviewResponse, Template, Translation } from "../types/api";
import { extractPlaceholders } from "../utils/placeholders";

interface Props {
  api: ApiClient;
  selectedTemplate: Template | null;
  translations: Translation[];
  onStatus: (msg: string, isError?: boolean) => void;
}

export const PreviewPage: React.FC<Props> = ({
  api,
  selectedTemplate,
  translations,
  onStatus,
}) => {
  const [vars, setVars] = useState<Record<string, string>>({});
  const [preview, setPreview] = useState<PreviewResponse | null>(null);

  useEffect(() => {
    if (selectedTemplate) {
      setVars(
        Object.fromEntries(
          Object.entries(selectedTemplate.sample_vars || {}).map(([k, v]) => [k, String(v)])
        )
      );
      setPreview(null);
    }
  }, [selectedTemplate]);

  if (!selectedTemplate) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-6 text-sm text-slate-400">
        Select a template from the Dashboard to render SMS, Push, or Email previews.
      </div>
    );
  }

  const varNames = extractPlaceholders(
    `${selectedTemplate.subject || ""}\n${selectedTemplate.content}`
  );

  async function handleRender() {
    if (!selectedTemplate) return;
    try {
      const res = await api.previewTemplate(selectedTemplate.template_key, {
        sample_vars: vars,
        translation_id: translations[0]?.id ?? null,
      });
      setPreview(res);
      onStatus("Rendered channel preview.");
    } catch (err) {
      onStatus((err as Error).message, true);
    }
  }

  const borderClass =
    selectedTemplate.channel === "push"
      ? "border-l-4 border-l-sky-400"
      : selectedTemplate.channel === "email"
      ? "border-l-4 border-l-emerald-400"
      : "border-l-4 border-l-amber-400";

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-sky-400">
            Sample Variables — {selectedTemplate.template_key} ({selectedTemplate.channel})
          </h2>
          <button
            type="button"
            onClick={handleRender}
            className="rounded bg-blue-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-blue-500"
          >
            Render Side-by-Side
          </button>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          {varNames.map((name) => (
            <div key={name}>
              <label className="block text-xs text-slate-400">{name}</label>
              <input
                className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-sm"
                value={vars[name] ?? ""}
                onChange={(e) => setVars({ ...vars, [name]: e.target.value })}
                placeholder={`Value for ${name}`}
              />
            </div>
          ))}
        </div>
      </div>

      {preview && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className={`rounded-xl border border-slate-800 bg-slate-900/80 p-4 ${borderClass}`}>
            <div className="mb-2 flex justify-between text-xs uppercase text-slate-400">
              <span>{preview.channel} · English</span>
              <span>v{preview.source_version}</span>
            </div>
            {(preview.channel === "push" || preview.channel === "email") && (
              <div className="mb-1.5 font-semibold text-slate-100">
                {preview.channel === "email" ? "Subject: " : ""}
                {preview.rendered_english_subject || "(no title/subject)"}
              </div>
            )}
            <div className="whitespace-pre-wrap text-sm text-slate-200">
              {preview.rendered_english}
            </div>
          </div>

          <div className={`rounded-xl border border-slate-800 bg-slate-900/80 p-4 ${borderClass}`}>
            <div className="mb-2 flex justify-between text-xs uppercase text-slate-400">
              <span>{preview.channel} · Tamil ({preview.status})</span>
              <span>
                {preview.sms_parts !== null
                  ? `${preview.char_count} / 70 chars · ${preview.sms_parts} SMS part(s)`
                  : `${preview.subject_char_count}${preview.subject_limit ? `/${preview.subject_limit}` : ""} subj · ${preview.char_count}${preview.body_limit ? `/${preview.body_limit}` : ""} body`}
              </span>
            </div>
            {(preview.channel === "push" || preview.channel === "email") && (
              <div className="mb-1.5 font-semibold text-slate-100">
                {preview.channel === "email" ? "Subject: " : ""}
                {preview.rendered_tamil_subject || "(no title/subject)"}
              </div>
            )}
            <div className="whitespace-pre-wrap text-sm text-slate-100">
              {preview.rendered_tamil}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
