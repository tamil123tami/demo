import React, { useEffect, useState } from "react";
import { ConfirmDialog } from "../components/ConfirmDialog";
import type { ApiClient } from "../services/api";
import type { Project, ProjectApiKeyMetadata } from "../types/api";

interface Props {
  api: ApiClient;
  projects: Project[];
  activeProjectKey?: string;
  onRefreshProjects: () => Promise<void>;
  onSwitchApiKey: (nextKey: string) => Promise<void>;
  onStatus: (msg: string, isError?: boolean) => void;
}

export const ProjectsPage: React.FC<Props> = ({
  api,
  projects,
  activeProjectKey,
  onRefreshProjects,
  onSwitchApiKey,
  onStatus,
}) => {
  const [selectedProjectId, setSelectedProjectId] = useState<number | null>(null);
  const [keys, setKeys] = useState<ProjectApiKeyMetadata[]>([]);
  const [loadingKeys, setLoadingKeys] = useState(false);

  const [projKey, setProjKey] = useState("");
  const [projName, setProjName] = useState("");
  const [projDesc, setProjDesc] = useState("");

  const [newKeyName, setNewKeyName] = useState("backend-service");
  const [revealedKey, setRevealedKey] = useState<{
    projectKey: string;
    keyName: string;
    plaintext: string;
  } | null>(null);
  const [copied, setCopied] = useState(false);
  const [switchKeyInput, setSwitchKeyInput] = useState("");

  const [confirmAction, setConfirmAction] = useState<{
    kind: "rotate" | "revoke";
    keyRow: ProjectApiKeyMetadata;
  } | null>(null);
  const [busyConfirm, setBusyConfirm] = useState(false);

  const selectedProject =
    projects.find((p) => p.id === selectedProjectId) ?? projects[0] ?? null;

  useEffect(() => {
    if (selectedProject) {
      setSelectedProjectId(selectedProject.id);
      void loadKeys(selectedProject.id);
    } else {
      setKeys([]);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projects, selectedProject?.id]);

  async function loadKeys(projectId: number) {
    if (!api.hasKey()) return;
    setLoadingKeys(true);
    try {
      const list = await api.listProjectKeys(projectId);
      setKeys(list);
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setLoadingKeys(false);
    }
  }

  async function handleCreateProject(e: React.FormEvent) {
    e.preventDefault();
    try {
      const created = await api.createProject({
        project_key: projKey.trim(),
        name: projName.trim() || projKey.trim(),
        description: projDesc.trim(),
      });
      setProjKey("");
      setProjName("");
      setProjDesc("");
      await onRefreshProjects();
      setSelectedProjectId(created.id);
      onStatus(`Created project '${created.project_key}'.`);
    } catch (err) {
      onStatus((err as Error).message, true);
    }
  }

  async function handleCreateKey(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedProject) return;
    try {
      const created = await api.createProjectKey(selectedProject.id, {
        name: newKeyName.trim() || "default",
      });
      setRevealedKey({
        projectKey: selectedProject.project_key,
        keyName: created.key.name,
        plaintext: created.plaintext_key,
      });
      setCopied(false);
      setNewKeyName("backend-service");
      await loadKeys(selectedProject.id);
      onStatus(
        `Created API key '${created.key.name}' for '${selectedProject.project_key}'. Copy it now — it will not be shown again.`
      );
    } catch (err) {
      onStatus((err as Error).message, true);
    }
  }

  async function handleConfirmKeyAction() {
    if (!confirmAction || !selectedProject) return;
    setBusyConfirm(true);
    try {
      if (confirmAction.kind === "rotate") {
        const res = await api.rotateProjectKey(selectedProject.id, confirmAction.keyRow.id);
        setRevealedKey({
          projectKey: selectedProject.project_key,
          keyName: res.key.name,
          plaintext: res.plaintext_key,
        });
        setCopied(false);
        onStatus(`Rotated key '${res.key.name}'. Old key is immediately revoked.`);
      } else {
        await api.revokeProjectKey(selectedProject.id, confirmAction.keyRow.id);
        onStatus(`Revoked API key '${confirmAction.keyRow.name}'.`);
      }
      await loadKeys(selectedProject.id);
      setConfirmAction(null);
    } catch (err) {
      onStatus((err as Error).message, true);
    } finally {
      setBusyConfirm(false);
    }
  }

  async function handleCopyRevealed() {
    if (!revealedKey) return;
    try {
      await navigator.clipboard?.writeText(revealedKey.plaintext);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  async function handleSwitchWithEnteredKey(e: React.FormEvent) {
    e.preventDefault();
    if (!switchKeyInput.trim()) return;
    await onSwitchApiKey(switchKeyInput.trim());
    setSwitchKeyInput("");
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100">
            Projects &amp; Scoped API Credentials
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Keys are hashed with SHA-256 on the server and kept strictly in memory (never saved to localStorage).
          </p>
        </div>

        <form onSubmit={handleSwitchWithEnteredKey} className="flex flex-wrap items-center gap-2">
          <input
            type="password"
            value={switchKeyInput}
            onChange={(e) => setSwitchKeyInput(e.target.value)}
            placeholder="Paste project X-API-Key to switch..."
            className="w-64 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <button
            type="submit"
            className="rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-indigo-500"
          >
            Switch Project Context
          </button>
        </form>
      </div>

      {revealedKey && (
        <div
          role="alert"
          className="rounded-xl border border-amber-300 bg-amber-50 p-4 dark:border-amber-700/70 dark:bg-amber-950/40"
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="text-sm font-bold text-amber-900 dark:text-amber-200">
                Save your new API key for &ldquo;{revealedKey.projectKey}&rdquo; ({revealedKey.keyName})
              </h3>
              <p className="mt-1 text-xs text-amber-800 dark:text-amber-300">
                This secret is displayed once and cannot be retrieved again after dismissing.
              </p>
              <code className="mt-2 block break-all rounded border border-amber-300 bg-white px-3 py-2 font-mono text-xs text-slate-900 dark:border-amber-800 dark:bg-slate-950 dark:text-amber-200">
                {revealedKey.plaintext}
              </code>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={handleCopyRevealed}
                className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-500"
              >
                {copied ? "Copied!" : "Copy Key"}
              </button>
              <button
                type="button"
                onClick={() => void onSwitchApiKey(revealedKey.plaintext)}
                className="rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500"
              >
                Use This Key Now
              </button>
              <button
                type="button"
                onClick={() => setRevealedKey(null)}
                className="rounded-lg border border-amber-400 px-2.5 py-1.5 text-xs font-medium text-amber-900 dark:border-amber-700 dark:text-amber-200"
              >
                Dismiss
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70">
            <h3 className="mb-3 text-base font-semibold text-slate-900 dark:text-sky-400">
              Accessible Projects ({projects.length})
            </h3>
            {projects.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                Connect with an API key to view projects.
              </p>
            ) : (
              <div className="space-y-2">
                {projects.map((p) => {
                  const isCurrentContext = p.project_key === activeProjectKey;
                  const isInspected = selectedProject?.id === p.id;
                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => setSelectedProjectId(p.id)}
                      className={`w-full rounded-lg border p-3 text-left transition ${
                        isInspected
                          ? "border-sky-500 bg-sky-50/70 dark:border-sky-500 dark:bg-sky-950/30"
                          : "border-slate-200 bg-slate-50 hover:border-slate-300 dark:border-slate-800 dark:bg-slate-950"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-sm font-bold text-slate-900 dark:text-slate-100">
                          {p.project_key}
                        </span>
                        {isCurrentContext && (
                          <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
                            ACTIVE CONTEXT
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 text-xs text-slate-600 dark:text-slate-300">{p.name}</div>
                      {p.description && (
                        <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                          {p.description}
                        </div>
                      )}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <form
            onSubmit={handleCreateProject}
            className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70"
          >
            <h3 className="text-base font-semibold text-slate-900 dark:text-sky-400">
              Create Tenant Project
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Requires bootstrap admin authentication (`TAMIL_NOTIFY_API_KEY`).
            </p>
            <input
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
              placeholder="project_key (e.g. mobile_app)"
              value={projKey}
              onChange={(e) => setProjKey(e.target.value)}
              required
            />
            <input
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
              placeholder="Project Display Name"
              value={projName}
              onChange={(e) => setProjName(e.target.value)}
              required
            />
            <input
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
              placeholder="Description (optional)"
              value={projDesc}
              onChange={(e) => setProjDesc(e.target.value)}
            />
            <button
              type="submit"
              className="w-full rounded-lg bg-sky-600 px-3 py-2 text-sm font-semibold text-white hover:bg-sky-500"
            >
              Create Project
            </button>
          </form>
        </div>

        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-2xs dark:border-slate-800 dark:bg-slate-900/70 lg:col-span-2">
          {!selectedProject ? (
            <div className="text-sm text-slate-500 dark:text-slate-400">
              Select a project to manage its API credentials.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-base font-semibold text-slate-900 dark:text-sky-400">
                    API Keys for <span className="font-mono">{selectedProject.project_key}</span>
                  </h3>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    Issue project-scoped `tn_live_...` keys, rotate compromised keys, or revoke access.
                  </p>
                </div>
                {loadingKeys && (
                  <span className="text-xs text-sky-600 dark:text-sky-400">Loading keys...</span>
                )}
              </div>

              <form onSubmit={handleCreateKey} className="flex flex-wrap gap-2">
                <input
                  className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
                  placeholder="Key label (e.g. prod-worker)"
                  value={newKeyName}
                  onChange={(e) => setNewKeyName(e.target.value)}
                  required
                />
                <button
                  type="submit"
                  className="rounded-lg bg-emerald-600 px-4 py-1.5 text-sm font-semibold text-white hover:bg-emerald-500"
                >
                  + Generate API Key
                </button>
              </form>

              {keys.length === 0 ? (
                <div className="rounded-lg border border-dashed border-slate-300 p-5 text-center text-sm text-slate-500 dark:border-slate-700 dark:text-slate-400">
                  No database API keys created for this project yet.
                </div>
              ) : (
                <div className="space-y-2">
                  {keys.map((k) => (
                    <div
                      key={k.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm dark:border-slate-800 dark:bg-slate-950"
                    >
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-slate-900 dark:text-slate-100">
                            {k.name}
                          </span>
                          <code className="rounded bg-slate-200 px-1.5 py-0.5 font-mono text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                            {k.key_prefix}...
                          </code>
                          <span
                            className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                              k.is_active
                                ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                                : "bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-300"
                            }`}
                          >
                            {k.is_active ? "active" : "revoked"}
                          </span>
                        </div>
                        <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                          Created: {new Date(k.created_at).toLocaleString()}
                          {k.last_used_at
                            ? ` · Last used: ${new Date(k.last_used_at).toLocaleString()}`
                            : " · Never used"}
                        </div>
                      </div>
                      {k.is_active && (
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={() => setConfirmAction({ kind: "rotate", keyRow: k })}
                            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                          >
                            Rotate
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmAction({ kind: "revoke", keyRow: k })}
                            className="rounded-lg bg-rose-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-rose-500"
                          >
                            Revoke
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      </div>

      <ConfirmDialog
        open={confirmAction !== null}
        title={
          confirmAction?.kind === "rotate"
            ? `Rotate key '${confirmAction.keyRow.name}'?`
            : `Revoke key '${confirmAction?.keyRow.name}'?`
        }
        description={
          confirmAction?.kind === "rotate"
            ? "A replacement key will be generated once and the current key will be immediately revoked."
            : "Any application using this API key will immediately fail authentication (HTTP 401)."
        }
        confirmLabel={confirmAction?.kind === "rotate" ? "Rotate Key" : "Revoke Key"}
        busy={busyConfirm}
        onConfirm={() => void handleConfirmKeyAction()}
        onCancel={() => setConfirmAction(null)}
      />
    </div>
  );
};
