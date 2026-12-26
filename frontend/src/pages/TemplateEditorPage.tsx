import React, { useEffect, useState } from "react";
import type { ApiClient } from "../services/api";
import type { ChannelType, Template, ToneType, Translation } from "../types/api";
import { extractPlaceholders } from "../utils/placeholders";

interface Props {
  api: ApiClient;
  templates: Template[];
  selectedTemplate: Template | null;
  translations: Translation[];
  onTemplateSaved: (tpl: Template) => Promise<void>;
  onRefreshTranslations: (key: string) => Promise<void>;
  onStatus: (msg: string, isError?: boolean) => void;
}

export const TemplateEditorPage: React.FC<Props> = ({
  api,
  templates,
  selectedTemplate,
  translations,
  onTemplateSaved,
  onRefreshTranslations,
  onStatus,
}) => {
  const [newKey, setNewKey] = useState("");
  const [newName, setNewName] = useState("");
  const [newCategory, setNewCategory] = useState("ecommerce");
  const [newChannel, setNewChannel] = useState<ChannelType>("sms");
  const [newTone, setNewTone] = useState<ToneType>("formal");
  const [newNotifType, setNewNotifType] = useState("general");
  const [newBrands, setNewBrands] = useState("PayFlow");
  const [newSubject, setNewSubject] = useState("");
  const [newContent, setNewContent] = useState("");

  const [editSubject, setEditSubject] = useState("");
  const [editContent, setEditContent] = useState("");
  const [editTone, setEditTone] = useState<ToneType>("neutral");
  const [editNotifType, setEditNotifType] = useState("general");
  const [editDesc, setEditDesc] = useState("");
  const [useTm, setUseTm] = useState(true);
  const [editTamilSubject, setEditTamilSubject] = useState("");
  const [editTamil, setEditTamil] = useState("");

  const latestTr = translations[0] ?? null;

  useEffect(() => {
    if (selectedTemplate) {
      setEditSubject(selectedTemplate.subject || "");
      setEditContent(selectedTemplate.content);
      setEditTone(selectedTemplate.tone || "neutral");
      setEditNotifType(selectedTemplate.notification_type || "general");
      setEditDesc(selectedTemplate.context_description || "");
    }
  }, [selectedTemplate]);

  useEffect(() => {
    setEditTamilSubject(latestTr?.translated_subject || "");
    setEditTamil(latestTr?.translated_content || "");
  }, [latestTr]);

  const detectedVars = extractPlaceholders(`${editSubject}\n${editContent}`);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    try {
      const created = await api.createTemplate({
        template_key: newKey.trim(),
        name: newName.trim() || newKey.trim(),
        subject: newSubject.trim(),
        content: newContent,
        category: newCategory.trim() || "general",
        notification_type: newNotifType.trim() || "general",
        tone: newTone,
        context_description: "",
        channel: newChannel,
        brand_names: newBrands
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        sample_vars: {},
      });
      setNewKey("");
      setNewName("");
      setNewSubject("");
      setNewContent("");
      await onTemplateSaved(created);
      onStatus(`Created template '${created.template_key}'.`);
    } catch (err) {
      onStatus((err as Error).message, true);
    }
  }

  async function handleUpdateSource() {
    if (!selectedTemplate) return;
    try {
      const updated = await api.updateTemplate(selectedTemplate.template_key, {
        subject: editSubject.trim(),
        content: editContent,
        tone: editTone,
        notification_type: editNotifType.trim() || "general",
        context_description: editDesc.trim(),
      });
      await onTemplateSaved(updated);
      onStatus(`Saved source v${updated.current_version}.`);
    } catch (err) {
      onStatus((err as Error).message, true);
    }
  }

  async function handleTranslate() {
    if (!selectedTemplate) return;
    try {
      onStatus("Translating...");
      const tr = await api.translateTemplate(selectedTemplate.template_key, {
        channel: selectedTemplate.channel,
        use_tm: useTm,
        context: {
          category: selectedTemplate.category,
          notification_type: editNotifType.trim() || "general",
          tone: editTone,
          description: editDesc.trim(),
        },
      });
      await onRefreshTranslations(selectedTemplate.template_key);
      onStatus(tr.tm_hit ? "Reused Translation Memory match (pending_review)." : "Translated and saved (pending_review).");
    } catch (err) {
      onStatus((err as Error).message, true);
    }
  }

  async function handleSaveTamilEdit() {
    if (!selectedTemplate || !latestTr) return;
    try {
      await api.editTranslation(latestTr.id, {
        translated_content: editTamil,
        translated_subject: editTamilSubject,
        actor: "react_editor",
      });
      await onRefreshTranslations(selectedTemplate.template_key);
      onStatus("Saved Tamil edit and revalidated.");
    } catch (err) {
      onStatus((err as Error).message, true);
    }
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
      <form
        onSubmit={handleCreate}
        className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/70 p-4"
      >
        <h2 className="text-base font-semibold text-sky-400">New Template ({templates.length} total)</h2>
        <input
          className="w-full rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm"
          placeholder="template_key (e.g. order_shipped)"
          value={newKey}
          onChange={(e) => setNewKey(e.target.value)}
          required
        />
        <input
          className="w-full rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm"
          placeholder="Display Name"
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
        />
        <div className="grid grid-cols-3 gap-2">
          <input
            className="rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-sm"
            value={newCategory}
            onChange={(e) => setNewCategory(e.target.value)}
            placeholder="category"
          />
          <select
            className="rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-sm"
            value={newChannel}
            onChange={(e) => setNewChannel(e.target.value as ChannelType)}
          >
            <option value="sms">sms</option>
            <option value="push">push</option>
            <option value="email">email</option>
          </select>
          <select
            className="rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-sm"
            value={newTone}
            onChange={(e) => setNewTone(e.target.value as ToneType)}
          >
            <option value="neutral">neutral</option>
            <option value="formal">formal</option>
            <option value="friendly">friendly</option>
          </select>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <input
            className="rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-sm"
            value={newNotifType}
            onChange={(e) => setNewNotifType(e.target.value)}
            placeholder="notification_type"
          />
          <input
            className="rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-sm"
            value={newBrands}
            onChange={(e) => setNewBrands(e.target.value)}
            placeholder="Brands (comma)"
          />
        </div>
        <input
          className="w-full rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm"
          placeholder="Push Title / Email Subject (optional)"
          value={newSubject}
          onChange={(e) => setNewSubject(e.target.value)}
        />
        <textarea
          className="w-full rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
          rows={3}
          placeholder="English template with {var}, {{var}}, ${var}, or %(var)s"
          value={newContent}
          onChange={(e) => setNewContent(e.target.value)}
          required
        />
        <button
          type="submit"
          className="w-full rounded bg-sky-600 px-3 py-2 text-sm font-semibold text-white hover:bg-sky-500"
        >
          Create Template
        </button>
      </form>

      <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-4 lg:col-span-2">
        {!selectedTemplate ? (
          <p className="text-sm text-slate-400">
            Select a template from the Dashboard (or create one on the left) to edit &amp; translate.
          </p>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="font-mono text-lg font-bold text-sky-300">
                  {selectedTemplate.template_key}
                </span>
                <span className="ml-2 rounded-full bg-slate-800 px-2.5 py-0.5 text-xs text-slate-300">
                  {selectedTemplate.channel} · v{selectedTemplate.current_version}
                </span>
              </div>
              <div className="flex items-center gap-3">
                <label className="flex items-center gap-1.5 text-xs text-slate-300">
                  <input
                    type="checkbox"
                    checked={useTm}
                    onChange={(e) => setUseTm(e.target.checked)}
                  />
                  Use TM
                </label>
                <button
                  type="button"
                  onClick={handleTranslate}
                  className="rounded bg-blue-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-blue-500"
                >
                  Translate to Tamil
                </button>
              </div>
            </div>

            <div className="space-y-2">
              <label className="block text-xs text-slate-400">
                Detected Placeholders:{" "}
                {detectedVars.length ? (
                  detectedVars.map((v) => (
                    <span
                      key={v}
                      className="mr-1.5 inline-block rounded bg-sky-950 px-2 py-0.5 font-mono text-sky-300"
                    >
                      {v}
                    </span>
                  ))
                ) : (
                  <span>none</span>
                )}
              </label>
              <input
                className="w-full rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm"
                placeholder="Push Title / Email Subject (optional)"
                value={editSubject}
                onChange={(e) => setEditSubject(e.target.value)}
              />
              <textarea
                className="w-full rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                rows={3}
                value={editContent}
                onChange={(e) => setEditContent(e.target.value)}
              />
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                <input
                  className="rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-sm"
                  value={editNotifType}
                  onChange={(e) => setEditNotifType(e.target.value)}
                  placeholder="notification_type"
                />
                <select
                  className="rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-sm"
                  value={editTone}
                  onChange={(e) => setEditTone(e.target.value as ToneType)}
                >
                  <option value="neutral">neutral</option>
                  <option value="formal">formal</option>
                  <option value="friendly">friendly</option>
                </select>
                <input
                  className="rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-sm"
                  value={editDesc}
                  onChange={(e) => setEditDesc(e.target.value)}
                  placeholder="context description"
                />
              </div>
              <button
                type="button"
                onClick={handleUpdateSource}
                className="rounded border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold hover:bg-slate-700"
              >
                Update Source &amp; Context
              </button>
            </div>

            {latestTr && (
              <div className="space-y-2 border-t border-slate-800 pt-4">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="font-semibold text-slate-200">
                    Latest Translation (#{latestTr.id})
                  </span>
                  <span className="rounded-full bg-slate-800 px-2 py-0.5 text-amber-300">
                    {latestTr.status}
                  </span>
                  {latestTr.tm_hit && (
                    <span className="rounded-full bg-emerald-950 px-2 py-0.5 text-emerald-300">
                      TM {Math.round((latestTr.tm_similarity ?? 1) * 100)}%
                    </span>
                  )}
                  {latestTr.is_stale && (
                    <span className="rounded-full bg-rose-950 px-2 py-0.5 text-rose-300">STALE</span>
                  )}
                </div>
                <input
                  className="w-full rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm"
                  placeholder="Tamil Push Title / Email Subject"
                  value={editTamilSubject}
                  onChange={(e) => setEditTamilSubject(e.target.value)}
                />
                <textarea
                  className="w-full rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                  rows={3}
                  value={editTamil}
                  onChange={(e) => setEditTamil(e.target.value)}
                />
                <button
                  type="button"
                  onClick={handleSaveTamilEdit}
                  className="rounded bg-slate-800 px-3 py-1.5 text-xs font-semibold hover:bg-slate-700"
                >
                  Save Tamil Edit &amp; Revalidate
                </button>
                {latestTr.validation_errors.map((err, idx) => (
                  <div
                    key={idx}
                    className="rounded border border-rose-500/40 bg-rose-950/40 px-3 py-1.5 text-xs text-rose-200"
                  >
                    ERROR [{err.code}]: {err.message}
                  </div>
                ))}
                {latestTr.validation_warnings.map((w, idx) => (
                  <div
                    key={idx}
                    className="rounded border border-amber-500/40 bg-amber-950/40 px-3 py-1.5 text-xs text-amber-200"
                  >
                    WARNING [{w.code}]: {w.message}
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};
