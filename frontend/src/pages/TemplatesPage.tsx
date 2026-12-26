import React, { useEffect, useState } from "react";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { HighlightedText } from "../components/HighlightedText";
import { TranslationStatusBadge } from "../components/StatusBadges";
import type { ApiClient } from "../services/api";
import type {
  ChannelType,
  Template,
  TemplateVersion,
  ToneType,
  Translation,
} from "../types/api";

interface Props {
  api: ApiClient;
  templates: Template[];
  selectedTemplate: Template | null;
  versions: TemplateVersion[];
  translations: Translation[];
  onSelectTemplate: (tpl: Template) => Promise<void>;
  onTemplatesChanged: (nextSelectedKey?: string) => Promise<void>;
  onOpenEditor: (tpl: Template) => Promise<void>;
  onStatus: (msg: string, isError?: boolean) => void;
}

export const TemplatesPage: React.FC<Props> = ({
  api,
  templates,
  selectedTemplate,
  versions,
  translations,
  onSelectTemplate,
  onTemplatesChanged,
  onOpenEditor,
  onStatus,
}) => {
  const [searchQuery, setSearchQuery] = useState("");
  const [filterCategory, setFilterCategory] = useState("");
  const [filterChannel, setFilterChannel] = useState("");
  const [staleOnly, setStaleOnly] = useState(false);
  const [filteredTemplates, setFilteredTemplates] = useState<Template[]>(templates);
  const [filtering, setFiltering] = useState(false);

  const [showCreate, setShowCreate] = useState(false);
  const [newKey, setNewKey] = useState("");
  const [newName, setNewName] = useState("");
  const [newCategory, setNewCategory] = useState("ecommerce");
  const [newChannel, setNewChannel] = useState<ChannelType>("sms");
  const [newTone, setNewTone] = useState<ToneType>("formal");
  const [newBrands, setNewBrands] = useState("PayFlow");
  const [newSubject, setNewSubject] = useState("");
  const [newContent, setNewContent] = useState("");

  const [confirmDelete, setConfirmDelete] = useState<Template | null>(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    setFilteredTemplates(templates);
  }, [templates]);

  async function applyFilters(e?: React.FormEvent) {
    if (e) e.preventDefault();
    if (!api.hasKey()) return;
    setFiltering(true);
    try {
      const res = await api.listTemplates({
        query: searchQuery.trim() || undefined,
        category: filterCategory.trim() || undefined,
        channel: filterChannel || undefined,
        stale_only: staleOnly,
      });
      setFilteredTemplates(res);
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setFiltering(false);
    }
  }

  async function handleCreateTemplate(e: React.FormEvent) {
    e.preventDefault();
    try {
      const created = await api.createTemplate({
        template_key: newKey.trim(),
        name: newName.trim() || newKey.trim(),
        subject: newSubject.trim(),
        content: newContent,
        category: newCategory.trim() || "general",
        notification_type: "general",
        tone: newTone,
        context_description: "",
        channel: newChannel,
        brand_names: newBrands
          .split(",")
          .map((b) => b.trim())
          .filter(Boolean),
        sample_vars: {},
      });
      setNewKey("");
      setNewName("");
      setNewSubject("");
      setNewContent("");
      setShowCreate(false);
      await onTemplatesChanged(created.template_key);
      onStatus(`Created template '${created.template_key}' (v1).`);
    } catch (err) {
      onStatus((err as Error).message, true);
    }
  }

  async function handleConfirmDelete() {
    if (!confirmDelete) return;
    setDeleting(true);
    try {
      await api.deleteTemplate(confirmDelete.template_key);
      onStatus(`Deleted template '${confirmDelete.template_key}'.`);
      setConfirmDelete(null);
      await onTemplatesChanged();
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100">
            Template Management
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Search, filter, inspect version history, and manage translation lifecycle per template.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate((prev) => !prev)}
          className="rounded-lg bg-sky-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-sky-500"
        >
          {showCreate ? "Close Form" : "+ New Template"}
        </button>
      </div>

      {showCreate && (
        <form
          onSubmit={handleCreateTemplate}
          className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70"
        >
          <h3 className="text-base font-semibold text-slate-900 dark:text-sky-400">
            Create Notification Template
          </h3>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <input
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
              placeholder="template_key (e.g. order_shipped)"
              value={newKey}
              onChange={(e) => setNewKey(e.target.value)}
              required
            />
            <input
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
              placeholder="Display Name"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
            />
            <input
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
              placeholder="Category (e.g. ecommerce)"
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value)}
            />
            <input
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
              placeholder="Protected brands (comma)"
              value={newBrands}
              onChange={(e) => setNewBrands(e.target.value)}
            />
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <select
              aria-label="New template channel"
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
              value={newChannel}
              onChange={(e) => setNewChannel(e.target.value as ChannelType)}
            >
              <option value="sms">sms</option>
              <option value="push">push</option>
              <option value="email">email</option>
            </select>
            <select
              aria-label="New template tone"
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
              value={newTone}
              onChange={(e) => setNewTone(e.target.value as ToneType)}
            >
              <option value="neutral">neutral</option>
              <option value="formal">formal</option>
              <option value="friendly">friendly</option>
            </select>
            <input
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
              placeholder="Push Title / Email Subject (optional)"
              value={newSubject}
              onChange={(e) => setNewSubject(e.target.value)}
            />
          </div>
          <textarea
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            rows={3}
            placeholder="English template with {var_name}, {{var_name}}, ${var_name}, or %(var_name)s"
            value={newContent}
            onChange={(e) => setNewContent(e.target.value)}
            required
          />
          <button
            type="submit"
            className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-500"
          >
            Save Template
          </button>
        </form>
      )}

      <form
        onSubmit={applyFilters}
        className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70"
      >
        <input
          className="min-w-48 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
          placeholder="Search key, name, or English text..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
        />
        <input
          className="w-36 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
          placeholder="Category"
          value={filterCategory}
          onChange={(e) => setFilterCategory(e.target.value)}
        />
        <select
          aria-label="Filter channel"
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
          value={filterChannel}
          onChange={(e) => setFilterChannel(e.target.value)}
        >
          <option value="">All channels</option>
          <option value="sms">sms</option>
          <option value="push">push</option>
          <option value="email">email</option>
        </select>
        <label className="flex items-center gap-1.5 text-xs font-medium text-slate-700 dark:text-slate-300">
          <input
            type="checkbox"
            checked={staleOnly}
            onChange={(e) => setStaleOnly(e.target.checked)}
          />
          Stale only
        </label>
        <button
          type="submit"
          disabled={filtering}
          className="rounded-lg bg-slate-800 px-3.5 py-1.5 text-sm font-semibold text-white hover:bg-slate-700 disabled:opacity-50 dark:bg-slate-700 dark:hover:bg-slate-600"
        >
          {filtering ? "Searching..." : "Filter"}
        </button>
      </form>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-2 lg:col-span-5">
          {filteredTemplates.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900/70 dark:text-slate-400">
              No templates match your filter criteria.
            </div>
          ) : (
            filteredTemplates.map((tpl) => {
              const active = selectedTemplate?.id === tpl.id;
              return (
                <button
                  key={tpl.id}
                  type="button"
                  onClick={() => void onSelectTemplate(tpl)}
                  className={`w-full rounded-xl border p-3.5 text-left transition ${
                    active
                      ? "border-sky-500 bg-sky-50/70 dark:border-sky-500 dark:bg-sky-950/30"
                      : "border-slate-200 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900/70"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-sm font-bold text-sky-700 dark:text-sky-300">
                      {tpl.template_key}
                    </span>
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold uppercase text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                      {tpl.channel} · v{tpl.current_version}
                    </span>
                  </div>
                  <div className="mt-1 text-xs font-medium text-slate-700 dark:text-slate-300">
                    {tpl.name} · {tpl.category} ({tpl.tone})
                  </div>
                  <div className="mt-1 truncate text-xs text-slate-500 dark:text-slate-400">
                    {tpl.content}
                  </div>
                </button>
              );
            })
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70 lg:col-span-7">
          {!selectedTemplate ? (
            <div className="py-12 text-center text-sm text-slate-500 dark:text-slate-400">
              Select a template on the left to inspect version history and translations.
            </div>
          ) : (
            <div className="space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 pb-4 dark:border-slate-800">
                <div>
                  <h3 className="font-mono text-lg font-bold text-slate-900 dark:text-sky-300">
                    {selectedTemplate.template_key}
                  </h3>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {selectedTemplate.name} · {selectedTemplate.category} · {selectedTemplate.channel} ·{" "}
                    {selectedTemplate.tone} · v{selectedTemplate.current_version}
                  </p>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => void onOpenEditor(selectedTemplate)}
                    className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-500"
                  >
                    Open in Editor
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmDelete(selectedTemplate)}
                    className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500"
                  >
                    Delete
                  </button>
                </div>
              </div>

              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-sm dark:border-slate-800 dark:bg-slate-950">
                <div className="mb-1 text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">
                  Latest English Source (v{selectedTemplate.current_version})
                </div>
                {selectedTemplate.subject && (
                  <div className="mb-1 font-semibold text-slate-800 dark:text-slate-200">
                    Subject:{" "}
                    <HighlightedText
                      text={selectedTemplate.subject}
                      brandNames={selectedTemplate.brand_names}
                    />
                  </div>
                )}
                <HighlightedText
                  text={selectedTemplate.content}
                  brandNames={selectedTemplate.brand_names}
                />
              </div>

              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <div>
                  <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                    English Version History ({versions.length})
                  </h4>
                  <div className="space-y-2">
                    {versions.map((v) => (
                      <div
                        key={v.id}
                        className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs dark:border-slate-800 dark:bg-slate-950"
                      >
                        <div className="font-semibold text-sky-700 dark:text-sky-300">
                          v{v.version_number} · {new Date(v.created_at).toLocaleDateString()}
                        </div>
                        <div className="mt-1 text-slate-700 dark:text-slate-300">{v.content}</div>
                      </div>
                    ))}
                  </div>
                </div>

                <div>
                  <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                    Translations ({translations.length})
                  </h4>
                  {translations.length === 0 ? (
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      No Tamil translations recorded yet.
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {translations.map((tr) => (
                        <div
                          key={tr.id}
                          className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs dark:border-slate-800 dark:bg-slate-950"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono text-slate-600 dark:text-slate-400">
                              #{tr.id} · v{tr.source_version}
                            </span>
                            <TranslationStatusBadge
                              status={tr.status}
                              isStale={tr.is_stale}
                              validationPassed={tr.validation_passed}
                            />
                          </div>
                          <div className="mt-1.5 text-slate-800 dark:text-slate-200">
                            {tr.translated_content}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      <ConfirmDialog
        open={confirmDelete !== null}
        title={`Delete template '${confirmDelete?.template_key}'?`}
        description="This permanently removes the template, its version history, and all translations."
        confirmLabel="Delete Template"
        busy={deleting}
        onConfirm={() => void handleConfirmDelete()}
        onCancel={() => setConfirmDelete(null)}
      />
    </div>
  );
};
