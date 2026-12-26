import React, { useEffect, useMemo, useState } from "react";
import { ApiClient } from "./services/api";
import { DashboardPage, type NavTab } from "./pages/DashboardPage";
import { GlossaryPage } from "./pages/GlossaryPage";
import { JobsPage } from "./pages/JobsPage";
import { MemoryPage } from "./pages/MemoryPage";
import { PreviewPage } from "./pages/PreviewPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { TemplateEditorPage } from "./pages/TemplateEditorPage";
import { TemplatesPage } from "./pages/TemplatesPage";
import type {
  DashboardStats,
  GlossaryTerm,
  Project,
  Template,
  TemplateVersion,
  Translation,
  TranslationJob,
} from "./types/api";

const NAV_ITEMS: { id: NavTab; label: string }[] = [
  { id: "dashboard", label: "Dashboard" },
  { id: "projects", label: "Projects & Keys" },
  { id: "templates", label: "Templates" },
  { id: "editor", label: "Translation Editor" },
  { id: "jobs", label: "Async Jobs" },
  { id: "memory", label: "Translation Memory" },
  { id: "glossary", label: "Glossary" },
  { id: "preview", label: "Preview & Runtime" },
];

export const App: React.FC = () => {
  const [tab, setTab] = useState<NavTab>("dashboard");
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const [apiKey, setApiKey] = useState("");
  const [statusMsg, setStatusMsg] = useState("Enter X-API-Key and click Connect.");
  const [isError, setIsError] = useState(false);
  const [loading, setLoading] = useState(false);

  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [selectedTemplate, setSelectedTemplate] = useState<Template | null>(null);
  const [versions, setVersions] = useState<TemplateVersion[]>([]);
  const [translations, setTranslations] = useState<Translation[]>([]);
  const [recentTranslations, setRecentTranslations] = useState<Translation[]>([]);
  const [failedValidationCount, setFailedValidationCount] = useState<number | null>(null);
  const [glossary, setGlossary] = useState<GlossaryTerm[]>([]);
  const [jobs, setJobs] = useState<TranslationJob[]>([]);

  const api = useMemo(() => new ApiClient(apiKey), [apiKey]);

  useEffect(() => {
    const rootEl = document.documentElement;
    if (theme === "dark") {
      rootEl.classList.add("dark");
    } else {
      rootEl.classList.remove("dark");
    }
  }, [theme]);

  function setStatus(msg: string, err = false) {
    setStatusMsg(msg);
    setIsError(err);
  }

  async function refreshWithClient(client: ApiClient) {
    setLoading(true);
    try {
      const [s, projs, tpls, gl, jobList] = await Promise.all([
        client.getDashboardStats(),
        client.listProjects(),
        client.listTemplates(),
        client.listGlossary(),
        client.listJobs(),
      ]);
      setStats(s);
      setProjects(projs);
      setTemplates(tpls);
      setGlossary(gl);
      setJobs(jobList);

      // Compute real failed validations & recent translation activity across project templates.
      const trBatches = await Promise.all(
        tpls.slice(0, 25).map((t) => client.listTranslations(t.template_key, true))
      );
      const flatTrs = trBatches.flat().sort((a, b) => {
        return new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime();
      });
      setRecentTranslations(flatTrs);
      setFailedValidationCount(flatTrs.filter((t) => !t.validation_passed).length);

      setStatus(
        `Connected to '${s.project_key ?? projs[0]?.project_key ?? "default"}' (${tpls.length} templates, ${gl.length} glossary terms).`
      );
    } catch (err) {
      setStatus((err as Error).message, true);
    } finally {
      setLoading(false);
    }
  }

  async function refreshAll() {
    await refreshWithClient(api);
  }

  async function handleSwitchApiKey(nextKey: string) {
    const nextClient = new ApiClient(nextKey);
    setApiKey(nextKey);
    setSelectedTemplate(null);
    setVersions([]);
    setTranslations([]);
    await refreshWithClient(nextClient);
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

  const activeProjectKey = stats?.project_key ?? projects[0]?.project_key;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <div className="flex min-h-screen">
        {/* Sidebar (desktop fixed, mobile toggleable drawer) */}
        <aside
          aria-label="Primary navigation"
          className={`${
            mobileNavOpen ? "fixed inset-y-0 left-0 z-40 block" : "hidden"
          } w-64 shrink-0 border-r border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 lg:block`}
        >
          <div className="mb-6 flex items-center justify-between">
            <div>
              <div className="text-lg font-bold tracking-tight text-sky-600 dark:text-sky-400">
                TamilNotify
              </div>
              <div className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                Developer Localization Console
              </div>
            </div>
            <button
              type="button"
              onClick={() => setMobileNavOpen(false)}
              className="rounded p-1 text-xs text-slate-500 lg:hidden"
            >
              Close
            </button>
          </div>

          <div className="mb-4 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-950">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
              Active Workspace
            </div>
            <div className="mt-0.5 font-mono font-bold text-slate-800 dark:text-sky-300">
              {activeProjectKey ?? "disconnected"}
            </div>
          </div>

          <nav className="space-y-1">
            {NAV_ITEMS.map((item) => {
              const active = tab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    setTab(item.id);
                    setMobileNavOpen(false);
                  }}
                  className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm font-medium transition ${
                    active
                      ? "bg-sky-600 text-white"
                      : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800/80"
                  }`}
                >
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </aside>

        {/* Main Content */}
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="border-b border-slate-200 bg-white px-4 py-3 dark:border-slate-800 dark:bg-slate-900/90 sm:px-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  aria-label="Open menu"
                  onClick={() => setMobileNavOpen(true)}
                  className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-semibold lg:hidden dark:border-slate-700"
                >
                  Menu
                </button>
                <p
                  role="status"
                  className={`text-xs ${
                    isError
                      ? "font-semibold text-rose-600 dark:text-rose-400"
                      : "text-slate-600 dark:text-slate-400"
                  }`}
                >
                  {statusMsg}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="password"
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder="Enter X-API-Key"
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => void refreshAll()}
                  className="rounded-lg bg-blue-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
                >
                  {loading ? "Loading..." : "Connect / Refresh"}
                </button>
                <button
                  type="button"
                  aria-label="Toggle theme"
                  onClick={() => setTheme((prev) => (prev === "dark" ? "light" : "dark"))}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                >
                  {theme === "dark" ? "Light Theme" : "Dark Theme"}
                </button>
              </div>
            </div>
          </header>

          <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
            {tab === "dashboard" && (
              <DashboardPage
                stats={stats}
                projects={projects}
                templates={templates}
                jobs={jobs}
                recentTranslations={recentTranslations}
                failedValidationCount={failedValidationCount}
                loading={loading}
                onSelectTemplate={async (tpl, targetTab = "editor") => {
                  await loadTemplateDetails(tpl);
                  setTab(targetTab);
                }}
                onNavigate={setTab}
              />
            )}
            {tab === "projects" && (
              <ProjectsPage
                api={api}
                projects={projects}
                activeProjectKey={activeProjectKey}
                onRefreshProjects={async () => {
                  const projs = await api.listProjects();
                  setProjects(projs);
                }}
                onSwitchApiKey={handleSwitchApiKey}
                onStatus={setStatus}
              />
            )}
            {tab === "templates" && (
              <TemplatesPage
                api={api}
                templates={templates}
                selectedTemplate={selectedTemplate}
                versions={versions}
                translations={translations}
                onSelectTemplate={loadTemplateDetails}
                onTemplatesChanged={async (nextKey) => {
                  await refreshAll();
                  if (nextKey) {
                    const tpls = await api.listTemplates();
                    const found = tpls.find((t) => t.template_key === nextKey);
                    if (found) await loadTemplateDetails(found);
                  } else {
                    setSelectedTemplate(null);
                    setVersions([]);
                    setTranslations([]);
                  }
                }}
                onOpenEditor={async (tpl) => {
                  await loadTemplateDetails(tpl);
                  setTab("editor");
                }}
                onStatus={setStatus}
              />
            )}
            {tab === "editor" && (
              <TemplateEditorPage
                api={api}
                templates={templates}
                selectedTemplate={selectedTemplate}
                translations={translations}
                glossary={glossary}
                onSelectTemplate={loadTemplateDetails}
                onTemplateSaved={async (tpl) => {
                  await refreshAll();
                  await loadTemplateDetails(tpl);
                }}
                onRefreshTranslations={async () => {
                  await refreshAll();
                  if (selectedTemplate) {
                    await loadTemplateDetails(selectedTemplate);
                  }
                }}
                onStatus={setStatus}
              />
            )}
            {tab === "jobs" && (
              <JobsPage
                api={api}
                templates={templates}
                jobs={jobs}
                onRefreshJobs={async (st) => {
                  const list = await api.listJobs(st);
                  setJobs(list);
                  const s = await api.getDashboardStats();
                  setStats(s);
                }}
                onOpenTemplateEditor={async (tpl) => {
                  await loadTemplateDetails(tpl);
                  setTab("editor");
                }}
                onStatus={setStatus}
              />
            )}
            {tab === "memory" && (
              <MemoryPage
                api={api}
                activeProjectKey={activeProjectKey}
                onStatus={setStatus}
              />
            )}
            {tab === "glossary" && (
              <GlossaryPage
                api={api}
                glossary={glossary}
                onRefreshGlossary={async () => {
                  await refreshAll();
                  if (selectedTemplate) {
                    await loadTemplateDetails(selectedTemplate);
                  }
                }}
                onStatus={setStatus}
              />
            )}
            {tab === "preview" && (
              <PreviewPage
                api={api}
                templates={templates}
                selectedTemplate={selectedTemplate}
                translations={translations}
                onSelectTemplate={loadTemplateDetails}
                onStatus={setStatus}
              />
            )}
          </main>
        </div>
      </div>
    </div>
  );
};
