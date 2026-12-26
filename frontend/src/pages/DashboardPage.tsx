import React from "react";
import { JobStatusBadge, TranslationStatusBadge } from "../components/StatusBadges";
import type { DashboardStats, Project, Template, Translation, TranslationJob } from "../types/api";

export type NavTab =
  | "dashboard"
  | "projects"
  | "templates"
  | "editor"
  | "jobs"
  | "memory"
  | "glossary"
  | "preview";

interface Props {
  stats: DashboardStats | null;
  projects: Project[];
  templates: Template[];
  jobs: TranslationJob[];
  recentTranslations: Translation[];
  failedValidationCount: number | null;
  loading: boolean;
  onSelectTemplate: (tpl: Template, targetTab?: NavTab) => void;
  onNavigate: (tab: NavTab) => void;
}

export const DashboardPage: React.FC<Props> = ({
  stats,
  projects,
  templates,
  jobs,
  recentTranslations,
  failedValidationCount,
  loading,
  onSelectTemplate,
  onNavigate,
}) => {
  const templateById = new Map<number, Template>(templates.map((t) => [t.id, t]));

  const jobCounts = jobs.reduce(
    (acc, j) => {
      if (j.status === "queued" || j.status === "running") acc.active += 1;
      else if (j.status === "completed") acc.completed += 1;
      else if (j.status === "failed") acc.failed += 1;
      return acc;
    },
    { active: 0, completed: 0, failed: 0 }
  );

  const cards = [
    { label: "Total Projects", value: projects.length, accent: "text-indigo-600 dark:text-indigo-400" },
    { label: "Total Templates", value: stats?.total_templates ?? templates.length, accent: "text-sky-600 dark:text-sky-400" },
    { label: "Awaiting Review", value: stats?.pending_review ?? 0, accent: "text-amber-600 dark:text-amber-400" },
    { label: "Approved Tamil", value: stats?.approved_translations ?? 0, accent: "text-emerald-600 dark:text-emerald-400" },
    {
      label: "Failed Validations",
      value: failedValidationCount !== null ? failedValidationCount : "—",
      accent: "text-rose-600 dark:text-rose-400",
    },
    { label: "Stale Translations", value: stats?.stale_translations ?? 0, accent: "text-orange-600 dark:text-orange-400" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100">
            Workspace Overview
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Active workspace:{" "}
            <span className="font-mono font-semibold text-sky-700 dark:text-sky-300">
              {stats?.project_key ?? (projects[0]?.project_key || "not connected")}
            </span>{" "}
            · Glossary terms: {stats?.glossary_terms ?? 0} · TM hits: {stats?.tm_hits ?? 0}
          </p>
        </div>
        {loading && (
          <span className="rounded-full bg-sky-100 px-3 py-1 text-xs font-medium text-sky-800 dark:bg-sky-950 dark:text-sky-300">
            Refreshing workspace...
          </span>
        )}
      </div>

      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 xl:grid-cols-6">
        {cards.map((c) => (
          <div
            key={c.label}
            className="rounded-xl border border-slate-200 bg-white p-4 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70"
          >
            <div className="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
              {c.label}
            </div>
            <div className={`mt-1.5 text-2xl font-bold ${c.accent}`}>{c.value}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70 lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-base font-semibold text-slate-900 dark:text-sky-400">
              Recent Translation Activity
            </h3>
            <button
              type="button"
              onClick={() => onNavigate("templates")}
              className="text-xs font-semibold text-sky-600 hover:underline dark:text-sky-400"
            >
              Manage Templates →
            </button>
          </div>
          {recentTranslations.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500 dark:border-slate-700 dark:text-slate-400">
              No translation activity yet. Connect with an API key and translate a template.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800 dark:text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Template</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Model / TM</th>
                    <th className="py-2">Tamil Output</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                  {recentTranslations.slice(0, 8).map((tr) => {
                    const tpl = templateById.get(tr.template_id);
                    return (
                      <tr
                        key={tr.id}
                        onClick={() => tpl && onSelectTemplate(tpl, "editor")}
                        className="cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/50"
                      >
                        <td className="py-2.5 pr-3 font-mono text-xs font-semibold text-sky-700 dark:text-sky-300">
                          {tpl ? tpl.template_key : `#${tr.template_id}`} · v{tr.source_version}
                        </td>
                        <td className="py-2.5 pr-3">
                          <TranslationStatusBadge
                            status={tr.status}
                            isStale={tr.is_stale}
                            validationPassed={tr.validation_passed}
                          />
                        </td>
                        <td className="py-2.5 pr-3 text-xs text-slate-500 dark:text-slate-400">
                          {tr.tm_hit ? `TM (${Math.round((tr.tm_similarity ?? 1) * 100)}%)` : tr.model_name}
                        </td>
                        <td className="max-w-xs truncate py-2.5 text-slate-700 dark:text-slate-200">
                          {tr.translated_content}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-base font-semibold text-slate-900 dark:text-sky-400">
              Async Jobs Status
            </h3>
            <button
              type="button"
              onClick={() => onNavigate("jobs")}
              className="text-xs font-semibold text-sky-600 hover:underline dark:text-sky-400"
            >
              Open Jobs →
            </button>
          </div>

          <div className="mb-4 grid grid-cols-3 gap-2 text-center">
            <div className="rounded-lg bg-slate-100 p-2 dark:bg-slate-950">
              <div className="text-xs text-slate-500 dark:text-slate-400">Active</div>
              <div className="text-lg font-bold text-sky-600 dark:text-sky-400">{jobCounts.active}</div>
            </div>
            <div className="rounded-lg bg-slate-100 p-2 dark:bg-slate-950">
              <div className="text-xs text-slate-500 dark:text-slate-400">Completed</div>
              <div className="text-lg font-bold text-emerald-600 dark:text-emerald-400">
                {stats?.jobs_completed ?? jobCounts.completed}
              </div>
            </div>
            <div className="rounded-lg bg-slate-100 p-2 dark:bg-slate-950">
              <div className="text-xs text-slate-500 dark:text-slate-400">Failed</div>
              <div className="text-lg font-bold text-rose-600 dark:text-rose-400">{jobCounts.failed}</div>
            </div>
          </div>

          {jobs.length === 0 ? (
            <p className="text-xs text-slate-500 dark:text-slate-400">
              No async translation jobs queued in this project yet.
            </p>
          ) : (
            <div className="space-y-2">
              {jobs.slice(0, 5).map((j) => (
                <div
                  key={j.id}
                  className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-950"
                >
                  <div>
                    <div className="font-mono font-semibold text-slate-800 dark:text-slate-200">
                      Job #{j.id} · {j.channel}
                    </div>
                    <div className="text-slate-500 dark:text-slate-400">
                      {j.latency_ms !== null ? `${j.latency_ms} ms` : "pending"}
                    </div>
                  </div>
                  <JobStatusBadge status={j.status} />
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-base font-semibold text-slate-900 dark:text-sky-400">
            Notification Templates ({templates.length})
          </h3>
          <button
            type="button"
            onClick={() => onNavigate("templates")}
            className="rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500"
          >
            + Create / Browse Templates
          </button>
        </div>
        {templates.length === 0 ? (
          <p className="text-sm text-slate-500 dark:text-slate-400">
            No templates loaded yet. Connect with your X-API-Key or create a template.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <tr>
                  <th className="py-2 pr-4">Key</th>
                  <th className="py-2 pr-4">Category / Tone</th>
                  <th className="py-2 pr-4">Channel</th>
                  <th className="py-2 pr-4">Version</th>
                  <th className="py-2">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {templates.map((tpl) => (
                  <tr
                    key={tpl.id}
                    onClick={() => onSelectTemplate(tpl, "editor")}
                    className="cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/50"
                  >
                    <td className="py-2.5 pr-4 font-mono font-semibold text-sky-700 dark:text-sky-300">
                      {tpl.template_key}
                    </td>
                    <td className="py-2.5 pr-4 text-slate-600 dark:text-slate-300">
                      {tpl.category} · {tpl.tone}
                    </td>
                    <td className="py-2.5 pr-4 text-xs font-semibold uppercase text-slate-600 dark:text-slate-300">
                      {tpl.channel}
                    </td>
                    <td className="py-2.5 pr-4">v{tpl.current_version}</td>
                    <td className="max-w-md truncate py-2.5 text-slate-500 dark:text-slate-400">
                      {tpl.content}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
