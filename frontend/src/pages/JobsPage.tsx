import React, { useState } from "react";
import { JobStatusBadge, TranslationStatusBadge } from "../components/StatusBadges";
import type { ApiClient } from "../services/api";
import type {
  ChannelType,
  Template,
  TranslationJob,
  TranslationJobResult,
} from "../types/api";

interface Props {
  api: ApiClient;
  templates: Template[];
  jobs: TranslationJob[];
  onRefreshJobs: (status?: string) => Promise<void>;
  onOpenTemplateEditor: (tpl: Template) => Promise<void>;
  onStatus: (msg: string, isError?: boolean) => void;
}

export const JobsPage: React.FC<Props> = ({
  api,
  templates,
  jobs,
  onRefreshJobs,
  onOpenTemplateEditor,
  onStatus,
}) => {
  const [selectedKey, setSelectedKey] = useState("");
  const [channelOverride, setChannelOverride] = useState<"" | ChannelType>("");
  const [useTm, setUseTm] = useState(true);
  const [statusFilter, setStatusFilter] = useState("all");
  const [busyId, setBusyId] = useState<number | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [inspectedResult, setInspectedResult] = useState<TranslationJobResult | null>(null);

  const tplById = new Map<number, Template>(templates.map((t) => [t.id, t]));
  const effectiveKey = selectedKey || templates[0]?.template_key || "";

  async function handleSubmitJob(e: React.FormEvent) {
    e.preventDefault();
    if (!effectiveKey) return;
    setSubmitting(true);
    try {
      const job = await api.enqueueTranslationJob(effectiveKey, {
        channel: channelOverride || undefined,
        use_tm: useTm,
      });
      await onRefreshJobs(statusFilter);
      onStatus(`Submitted async job #${job.id} (${job.status}).`);
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRefreshSingle(jobId: number) {
    setBusyId(jobId);
    try {
      const latest = await api.getJob(jobId);
      await onRefreshJobs(statusFilter);
      onStatus(`Job #${jobId} status: ${latest.status}`);
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setBusyId(null);
    }
  }

  async function handleFetchResult(jobId: number) {
    setBusyId(jobId);
    try {
      const res = await api.getJobResult(jobId);
      setInspectedResult(res);
      onStatus(`Loaded result for job #${jobId}.`);
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setBusyId(null);
    }
  }

  async function handleRetry(jobId: number) {
    setBusyId(jobId);
    try {
      const retried = await api.retryJob(jobId);
      await onRefreshJobs(statusFilter);
      onStatus(`Retried job #${retried.id} (${retried.status}).`);
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setBusyId(null);
    }
  }

  const displayedJobs =
    statusFilter === "all" ? jobs : jobs.filter((j) => j.status === statusFilter);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100">
          Async Translation Jobs
        </h2>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Queue background translations, poll live job states, retrieve validated outputs, and retry failures safely.
        </p>
      </div>

      <form
        onSubmit={handleSubmitJob}
        className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70"
      >
        <select
          aria-label="Template for async job"
          value={effectiveKey}
          onChange={(e) => setSelectedKey(e.target.value)}
          className="min-w-56 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
          disabled={templates.length === 0}
        >
          {templates.length === 0 ? (
            <option value="">No templates in project</option>
          ) : (
            templates.map((t) => (
              <option key={t.id} value={t.template_key}>
                {t.template_key} ({t.channel} · v{t.current_version})
              </option>
            ))
          )}
        </select>

        <select
          aria-label="Channel override"
          value={channelOverride}
          onChange={(e) => setChannelOverride(e.target.value as "" | ChannelType)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
        >
          <option value="">Template default channel</option>
          <option value="sms">sms</option>
          <option value="push">push</option>
          <option value="email">email</option>
        </select>

        <label className="flex items-center gap-1.5 text-xs font-medium text-slate-700 dark:text-slate-300">
          <input
            type="checkbox"
            checked={useTm}
            onChange={(e) => setUseTm(e.target.checked)}
          />
          Use TM
        </label>

        <button
          type="submit"
          disabled={submitting || !effectiveKey}
          className="rounded-lg bg-sky-600 px-4 py-1.5 text-sm font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
        >
          {submitting ? "Submitting..." : "Submit Async Job"}
        </button>
      </form>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-base font-semibold text-slate-900 dark:text-sky-400">
            Job Queue ({displayedJobs.length})
          </h3>
          <div className="flex items-center gap-2">
            <select
              aria-label="Filter jobs by status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                void onRefreshJobs(e.target.value);
              }}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="all">all statuses</option>
              <option value="queued">queued</option>
              <option value="running">running</option>
              <option value="completed">completed</option>
              <option value="failed">failed</option>
            </select>
            <button
              type="button"
              onClick={() => void onRefreshJobs(statusFilter)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              Refresh Jobs
            </button>
          </div>
        </div>

        {displayedJobs.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500 dark:border-slate-700 dark:text-slate-400">
            No async jobs found for this filter.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Job ID</th>
                  <th className="py-2 pr-3">Template</th>
                  <th className="py-2 pr-3">Channel</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Latency</th>
                  <th className="py-2 pr-3">Error / Note</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {displayedJobs.map((j) => {
                  const tpl = tplById.get(j.template_id);
                  return (
                    <tr key={j.id}>
                      <td className="py-2.5 pr-3 font-mono font-semibold text-slate-900 dark:text-slate-200">
                        #{j.id}
                      </td>
                      <td className="py-2.5 pr-3 font-mono text-xs text-sky-700 dark:text-sky-300">
                        {tpl ? tpl.template_key : `template #${j.template_id}`}
                      </td>
                      <td className="py-2.5 pr-3 text-xs uppercase">{j.channel}</td>
                      <td className="py-2.5 pr-3">
                        <JobStatusBadge status={j.status} />
                      </td>
                      <td className="py-2.5 pr-3 text-xs text-slate-500 dark:text-slate-400">
                        {j.latency_ms !== null ? `${j.latency_ms} ms` : "—"}
                      </td>
                      <td className="max-w-xs truncate py-2.5 pr-3 text-xs text-rose-600 dark:text-rose-300">
                        {j.error_message || "—"}
                      </td>
                      <td className="py-2.5">
                        <div className="flex flex-wrap gap-1.5">
                          <button
                            type="button"
                            disabled={busyId === j.id}
                            onClick={() => void handleRefreshSingle(j.id)}
                            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                          >
                            Refresh Status
                          </button>
                          {j.status === "completed" && (
                            <button
                              type="button"
                              disabled={busyId === j.id}
                              onClick={() => void handleFetchResult(j.id)}
                              className="rounded bg-emerald-600 px-2 py-1 text-xs font-semibold text-white hover:bg-emerald-500"
                            >
                              View Result
                            </button>
                          )}
                          {j.status === "failed" && (
                            <button
                              type="button"
                              disabled={busyId === j.id}
                              onClick={() => void handleRetry(j.id)}
                              className="rounded bg-amber-600 px-2 py-1 text-xs font-semibold text-white hover:bg-amber-500"
                            >
                              Retry Job
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {inspectedResult && (
        <div className="rounded-xl border border-emerald-200 bg-white p-5 shadow-2xs dark:border-emerald-800/50 dark:bg-slate-900/70 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-base font-semibold text-emerald-700 dark:text-emerald-400">
              Job #{inspectedResult.job.id} Result
            </h3>
            <div className="flex items-center gap-2">
              {inspectedResult.translation && (
                <TranslationStatusBadge
                  status={inspectedResult.translation.status}
                  isStale={inspectedResult.translation.is_stale}
                  validationPassed={inspectedResult.translation.validation_passed}
                />
              )}
              {(() => {
                const tpl = tplById.get(inspectedResult.job.template_id);
                return tpl ? (
                  <button
                    type="button"
                    onClick={() => void onOpenTemplateEditor(tpl)}
                    className="rounded bg-blue-600 px-2.5 py-1 text-xs font-semibold text-white"
                  >
                    Review in Editor
                  </button>
                ) : null;
              })()}
            </div>
          </div>
          {inspectedResult.translation ? (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm dark:border-slate-800 dark:bg-slate-950">
              {inspectedResult.translation.translated_subject && (
                <div className="mb-1 font-semibold">
                  Subject: {inspectedResult.translation.translated_subject}
                </div>
              )}
              <div>{inspectedResult.translation.translated_content}</div>
            </div>
          ) : (
            <p className="text-xs text-slate-500 dark:text-slate-400">
              No linked translation row found for this job.
            </p>
          )}
        </div>
      )}
    </div>
  );
};
