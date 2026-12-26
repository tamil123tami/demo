import React from "react";
import type { DashboardStats, Template } from "../types/api";

interface Props {
  stats: DashboardStats | null;
  templates: Template[];
  onSelectTemplate: (tpl: Template) => void;
}

export const DashboardPage: React.FC<Props> = ({ stats, templates, onSelectTemplate }) => {
  const cards = [
    { label: "Templates", value: stats?.total_templates ?? templates.length, accent: "text-sky-400" },
    { label: "Approved Tamil", value: stats?.approved_translations ?? 0, accent: "text-emerald-400" },
    { label: "Pending Review", value: stats?.pending_review ?? 0, accent: "text-amber-400" },
    { label: "Stale Translations", value: stats?.stale_translations ?? 0, accent: "text-rose-400" },
    { label: "TM Hits", value: stats?.tm_hits ?? 0, accent: "text-indigo-400" },
    { label: "Glossary Rules", value: stats?.glossary_terms ?? 0, accent: "text-teal-400" },
  ];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
        {cards.map((c) => (
          <div
            key={c.label}
            className="rounded-xl border border-slate-800 bg-slate-900/70 p-4"
          >
            <div className="text-xs uppercase tracking-wider text-slate-400">{c.label}</div>
            <div className={`mt-1 text-2xl font-bold ${c.accent}`}>{c.value}</div>
          </div>
        ))}
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="mb-3 text-base font-semibold text-sky-400">
          Notification Templates ({templates.length})
        </h2>
        {templates.length === 0 ? (
          <p className="text-sm text-slate-400">
            No templates loaded yet. Connect with your API key or create a template in the Editor.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="py-2 pr-4">Key</th>
                  <th className="py-2 pr-4">Category / Tone</th>
                  <th className="py-2 pr-4">Channel</th>
                  <th className="py-2 pr-4">Version</th>
                  <th className="py-2">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {templates.map((tpl) => (
                  <tr
                    key={tpl.id}
                    onClick={() => onSelectTemplate(tpl)}
                    className="cursor-pointer hover:bg-slate-800/50"
                  >
                    <td className="py-2.5 pr-4 font-mono font-semibold text-sky-300">
                      {tpl.template_key}
                    </td>
                    <td className="py-2.5 pr-4 text-slate-300">
                      {tpl.category} · {tpl.tone}
                    </td>
                    <td className="py-2.5 pr-4 uppercase text-xs font-semibold text-slate-300">
                      {tpl.channel}
                    </td>
                    <td className="py-2.5 pr-4">v{tpl.current_version}</td>
                    <td className="py-2.5 max-w-md truncate text-slate-400">{tpl.content}</td>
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
