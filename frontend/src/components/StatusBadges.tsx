import React from "react";

export const TranslationStatusBadge: React.FC<{
  status: string;
  isStale?: boolean;
  validationPassed?: boolean;
}> = ({ status, isStale, validationPassed }) => {
  const statusStyles: Record<string, string> = {
    approved:
      "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/80 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800",
    pending_review:
      "bg-amber-100 text-amber-800 dark:bg-amber-950/80 dark:text-amber-300 border-amber-200 dark:border-amber-800",
    rejected:
      "bg-rose-100 text-rose-800 dark:bg-rose-950/80 dark:text-rose-300 border-rose-200 dark:border-rose-800",
    superseded:
      "bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300 border-slate-300 dark:border-slate-700",
  };

  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      <span
        className={`rounded-full border px-2 py-0.5 text-xs font-semibold ${
          statusStyles[status] ??
          "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300 border-slate-300 dark:border-slate-700"
        }`}
      >
        {status}
      </span>
      {isStale && (
        <span className="rounded-full border border-orange-200 bg-orange-100 px-2 py-0.5 text-xs font-semibold text-orange-800 dark:border-orange-800 dark:bg-orange-950/80 dark:text-orange-300">
          STALE
        </span>
      )}
      {validationPassed === false && (
        <span className="rounded-full border border-rose-200 bg-rose-100 px-2 py-0.5 text-xs font-semibold text-rose-800 dark:border-rose-800 dark:bg-rose-950/80 dark:text-rose-300">
          VALIDATION FAILED
        </span>
      )}
    </span>
  );
};

export const JobStatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const styles: Record<string, string> = {
    completed: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/80 dark:text-emerald-300",
    failed: "bg-rose-100 text-rose-800 dark:bg-rose-950/80 dark:text-rose-300",
    running: "bg-sky-100 text-sky-800 dark:bg-sky-950/80 dark:text-sky-300",
    queued: "bg-amber-100 text-amber-800 dark:bg-amber-950/80 dark:text-amber-300",
  };
  return (
    <span
      className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-semibold ${
        styles[status] ?? "bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
      }`}
    >
      {status}
    </span>
  );
};
