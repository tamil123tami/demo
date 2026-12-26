import React, { useMemo, useState } from "react";
import { ApiClient } from "./services/api";
import { DashboardPage } from "./pages/DashboardPage";
import { ManagementPage } from "./pages/ManagementPage";
import { PreviewPage } from "./pages/PreviewPage";
import { TemplateEditorPage } from "./pages/TemplateEditorPage";
import type {
  DashboardStats,
  GlossaryTerm,
  Template,
  TemplateVersion,
  Translation,
} from "./types/api";

type Tab = "dashboard" | "editor" | "preview" | "management";

export const App: React.FC = () => {
  const [tab, setTab] = useState<Tab>("dashboard");
  const [apiKey, setApiKey] = useState("");
  const [statusMsg, setStatusMsg] = useState("Enter X-API-Key and click Connect.");
  const [isError, setIsError] = useState(false);

  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [selectedTemplate, setSelectedTemplate] = useState<Template | null>(null);
  const [versions, setVersions] = useState<TemplateVersion[]>([]);
  const [translations, setTranslations] = useState<Translation[]>([]);
  const [glossary, setGlossary] = useState<GlossaryTerm[]>([]);

  const api = useMemo(() => new ApiClient(apiKey), [apiKey]);

  function setStatus(msg: string, err = false) {
    setStatusMsg(msg);
    setIsError(err);
  }

  async function refreshAll() {
    try {
      const [s, tpls, gl] = await Promise.all([
        api.getDashboardStats(),
        api.listTemplates(),
        api.listGlossary(),
      ]);
      setStats(s);
      setTemplates(tpls);
      setGlossary(gl);
      setStatus(`Loaded ${tpls.length} template(s) and ${gl.length} glossary term(s).`);
    } catch (err) {
      setStatus((err as Error).message, true);
    }
  }

  async function loadTemplateDetails(tpl: Template) {
    setSelectedTemplate(tpl);
    try {
      const [vers, trs] = await Promise.all([
        api.listVersions(tpl.template_key),
        api.listTranslations(tpl.template_key, true),
      ]);
      setVersions(vers);
      setTranslations(trs);
    } catch (err) {
      setStatus((err as Error).message, true);
    }
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-900/90 px-6 py-4">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-lg font-bold text-sky-400">TamilNotify Console</h1>
            <p className={`text-xs ${isError ? "text-rose-400" : "text-slate-400"}`}>
              {statusMsg}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="Enter X-API-Key"
              className="rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm"
            />
            <button
              type="button"
              onClick={refreshAll}
              className="rounded bg-blue-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-blue-500"
            >
              Connect / Refresh
            </button>
          </div>
        </div>
        <nav className="mx-auto mt-3 flex max-w-7xl flex-wrap gap-2">
          {(
            [
              ["dashboard", "1. Dashboard"],
              ["editor", "2. Template Editor"],
              ["preview", "3. Notification Preview"],
              ["management", "4. Translations & Glossary"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`rounded-lg px-3 py-1.5 text-sm font-medium ${
                tab === id
                  ? "bg-sky-600 text-white"
                  : "bg-slate-800/70 text-slate-300 hover:bg-slate-800"
              }`}
            >
              {label}
            </button>
          ))}
        </nav>
      </header>

      <main className="mx-auto max-w-7xl p-6">
        {tab === "dashboard" && (
          <DashboardPage
            stats={stats}
            templates={templates}
            onSelectTemplate={async (tpl) => {
              await loadTemplateDetails(tpl);
              setTab("editor");
            }}
          />
        )}
        {tab === "editor" && (
          <TemplateEditorPage
            api={api}
            templates={templates}
            selectedTemplate={selectedTemplate}
            translations={translations}
            onTemplateSaved={async (tpl) => {
              await refreshAll();
              await loadTemplateDetails(tpl);
            }}
            onRefreshTranslations={async (key) => {
              const trs = await api.listTranslations(key, true);
              setTranslations(trs);
              const s = await api.getDashboardStats();
              setStats(s);
            }}
            onStatus={setStatus}
          />
        )}
        {tab === "preview" && (
          <PreviewPage
            api={api}
            selectedTemplate={selectedTemplate}
            translations={translations}
            onStatus={setStatus}
          />
        )}
        {tab === "management" && (
          <ManagementPage
            api={api}
            selectedTemplate={selectedTemplate}
            versions={versions}
            translations={translations}
            glossary={glossary}
            onRefreshTranslations={async (key) => {
              const trs = await api.listTranslations(key, true);
              setTranslations(trs);
              const s = await api.getDashboardStats();
              setStats(s);
            }}
            onRefreshGlossary={async () => {
              const gl = await api.listGlossary();
              setGlossary(gl);
            }}
            onStatus={setStatus}
          />
        )}
      </main>
    </div>
  );
};
