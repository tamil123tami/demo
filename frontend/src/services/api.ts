import type {
  ChannelType,
  DashboardStats,
  GlossaryTerm,
  HealthStatus,
  NotificationContextPayload,
  PreviewResponse,
  Project,
  ProjectApiKeyCreated,
  ProjectApiKeyMetadata,
  RuntimeFetchResponse,
  Template,
  TemplateVersion,
  ToneType,
  Translation,
  TranslationJob,
  TranslationJobResult,
  TranslationMemoryMatch,
  UserRecord,
  ValidationResult,
} from "../types/api";

export class ApiError extends Error {
  readonly status: number;
  readonly detail: unknown;

  constructor(status: number, detail: unknown, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export class ApiClient {
  private baseUrl: string;
  private apiKey: string;

  constructor(apiKey: string, baseUrl = "") {
    this.apiKey = apiKey.trim();
    this.baseUrl = baseUrl.replace(/\/$/, "");
  }

  hasKey(): boolean {
    return Boolean(this.apiKey);
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    if (!this.apiKey) {
      throw new ApiError(401, "Missing API key", "Enter your X-API-Key to connect.");
    }
    const headers = new Headers(init.headers);
    headers.set("X-API-Key", this.apiKey);
    if (init.body && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    const res = await fetch(`${this.baseUrl}${path}`, { ...init, headers });
    const text = await res.text();
    let parsed: unknown = null;
    try {
      parsed = text ? JSON.parse(text) : null;
    } catch {
      parsed = text;
    }
    if (!res.ok) {
      const detail =
        parsed && typeof parsed === "object" && "detail" in parsed
          ? (parsed as { detail: unknown }).detail
          : res.statusText;
      const detailStr = typeof detail === "string" ? detail : JSON.stringify(detail);
      throw new ApiError(res.status, detail, `HTTP ${res.status}: ${detailStr}`);
    }
    return parsed as T;
  }

  health(): Promise<HealthStatus> {
    return this.request<HealthStatus>("/health");
  }

  getDashboardStats(): Promise<DashboardStats> {
    return this.request<DashboardStats>("/api/v1/dashboard/stats");
  }

  // Projects & API Keys
  listProjects(): Promise<Project[]> {
    return this.request<Project[]>("/api/v1/projects");
  }

  getProject(projectId: number): Promise<Project> {
    return this.request<Project>(`/api/v1/projects/${projectId}`);
  }

  createProject(payload: {
    project_key: string;
    name: string;
    description?: string;
    owner_id?: number | null;
  }): Promise<Project> {
    return this.request<Project>("/api/v1/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  listUsers(): Promise<UserRecord[]> {
    return this.request<UserRecord[]>("/api/v1/users");
  }

  listProjectKeys(projectId: number): Promise<ProjectApiKeyMetadata[]> {
    return this.request<ProjectApiKeyMetadata[]>(`/api/v1/projects/${projectId}/keys`);
  }

  createProjectKey(
    projectId: number,
    payload: { name?: string; user_id?: number | null }
  ): Promise<ProjectApiKeyCreated> {
    return this.request<ProjectApiKeyCreated>(`/api/v1/projects/${projectId}/keys`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  rotateProjectKey(projectId: number, keyId: number): Promise<ProjectApiKeyCreated> {
    return this.request<ProjectApiKeyCreated>(
      `/api/v1/projects/${projectId}/keys/${keyId}/rotate`,
      { method: "POST" }
    );
  }

  revokeProjectKey(projectId: number, keyId: number): Promise<ProjectApiKeyMetadata> {
    return this.request<ProjectApiKeyMetadata>(
      `/api/v1/projects/${projectId}/keys/${keyId}/revoke`,
      { method: "POST" }
    );
  }

  // Templates
  listTemplates(params?: {
    query?: string;
    category?: string;
    channel?: string;
    stale_only?: boolean;
  }): Promise<Template[]> {
    const qs = new URLSearchParams();
    if (params?.query) qs.set("query", params.query);
    if (params?.category) qs.set("category", params.category);
    if (params?.channel) qs.set("channel", params.channel);
    if (params?.stale_only) qs.set("stale_only", "true");
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<Template[]>(`/api/v1/templates${suffix}`);
  }

  createTemplate(payload: {
    template_key: string;
    name: string;
    subject?: string;
    content: string;
    category: string;
    notification_type: string;
    tone: ToneType;
    context_description: string;
    channel: ChannelType;
    brand_names: string[];
    sample_vars: Record<string, string>;
  }): Promise<Template> {
    return this.request<Template>("/api/v1/templates", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  updateTemplate(
    identifier: string | number,
    payload: Partial<{
      name: string;
      subject: string;
      content: string;
      category: string;
      notification_type: string;
      tone: ToneType;
      context_description: string;
      channel: ChannelType;
      brand_names: string[];
      sample_vars: Record<string, string>;
    }>
  ): Promise<Template> {
    return this.request<Template>(`/api/v1/templates/${encodeURIComponent(String(identifier))}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }

  deleteTemplate(identifier: string | number): Promise<void> {
    return this.request<void>(`/api/v1/templates/${encodeURIComponent(String(identifier))}`, {
      method: "DELETE",
    });
  }

  listVersions(identifier: string | number): Promise<TemplateVersion[]> {
    return this.request<TemplateVersion[]>(
      `/api/v1/templates/${encodeURIComponent(String(identifier))}/versions`
    );
  }

  listTranslations(identifier: string | number, includeStale = true): Promise<Translation[]> {
    return this.request<Translation[]>(
      `/api/v1/templates/${encodeURIComponent(String(identifier))}/translations?include_stale=${includeStale}`
    );
  }

  translateTemplate(
    identifier: string | number,
    payload: {
      channel?: ChannelType;
      strategy?: "opaque" | "hinted";
      use_tm?: boolean;
      tm_threshold?: number;
      context?: NotificationContextPayload;
    }
  ): Promise<Translation> {
    return this.request<Translation>(
      `/api/v1/templates/${encodeURIComponent(String(identifier))}/translate`,
      { method: "POST", body: JSON.stringify(payload) }
    );
  }

  validateStandalone(payload: {
    source_content: string;
    translated_content: string;
    source_subject?: string;
    translated_subject?: string;
    category?: string;
    notification_type?: string;
    tone?: ToneType;
    context_description?: string;
    channel?: ChannelType;
    brand_names?: string[];
    sample_vars?: Record<string, string>;
    glossary?: Record<string, string[]>;
  }): Promise<ValidationResult> {
    return this.request<ValidationResult>("/api/v1/validate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  validateTranslation(translationId: number): Promise<ValidationResult> {
    return this.request<ValidationResult>(`/api/v1/translations/${translationId}/validate`, {
      method: "POST",
    });
  }

  editTranslation(
    translationId: number,
    payload: { translated_content: string; translated_subject?: string; actor?: string; notes?: string }
  ): Promise<Translation> {
    return this.request<Translation>(`/api/v1/translations/${translationId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }

  approveTranslation(translationId: number, actor = "react_ui", notes?: string): Promise<Translation> {
    return this.request<Translation>(`/api/v1/translations/${translationId}/approve`, {
      method: "POST",
      body: JSON.stringify({ actor, notes }),
    });
  }

  rejectTranslation(translationId: number, actor = "react_ui", notes?: string): Promise<Translation> {
    return this.request<Translation>(`/api/v1/translations/${translationId}/reject`, {
      method: "POST",
      body: JSON.stringify({ actor, notes }),
    });
  }

  previewTemplate(
    identifier: string | number,
    payload: { sample_vars: Record<string, string>; translation_id?: number | null; channel?: ChannelType }
  ): Promise<PreviewResponse> {
    return this.request<PreviewResponse>(
      `/api/v1/templates/${encodeURIComponent(String(identifier))}/preview`,
      { method: "POST", body: JSON.stringify(payload) }
    );
  }

  fetchRuntime(
    identifier: string | number,
    payload: { variables: Record<string, string>; target_language?: string; channel?: ChannelType }
  ): Promise<RuntimeFetchResponse> {
    return this.request<RuntimeFetchResponse>(
      `/api/v1/templates/${encodeURIComponent(String(identifier))}/runtime`,
      { method: "POST", body: JSON.stringify(payload) }
    );
  }

  // Async Jobs
  enqueueTranslationJob(
    identifier: string | number,
    payload: {
      channel?: ChannelType;
      target_language?: string;
      use_tm?: boolean;
      context?: NotificationContextPayload;
    } = {}
  ): Promise<TranslationJob> {
    return this.request<TranslationJob>(
      `/api/v1/templates/${encodeURIComponent(String(identifier))}/translate-async`,
      { method: "POST", body: JSON.stringify(payload) }
    );
  }

  listJobs(status?: string): Promise<TranslationJob[]> {
    const suffix = status && status !== "all" ? `?status=${encodeURIComponent(status)}` : "";
    return this.request<TranslationJob[]>(`/api/v1/jobs${suffix}`);
  }

  getJob(jobId: number): Promise<TranslationJob> {
    return this.request<TranslationJob>(`/api/v1/jobs/${jobId}`);
  }

  getJobResult(jobId: number): Promise<TranslationJobResult> {
    return this.request<TranslationJobResult>(`/api/v1/jobs/${jobId}/result`);
  }

  retryJob(jobId: number): Promise<TranslationJob> {
    return this.request<TranslationJob>(`/api/v1/jobs/${jobId}/retry`, {
      method: "POST",
    });
  }

  // Glossary
  listGlossary(params?: { category?: string; active_only?: boolean; query?: string }): Promise<GlossaryTerm[]> {
    const qs = new URLSearchParams();
    if (params?.category) qs.set("category", params.category);
    if (params?.active_only) qs.set("active_only", "true");
    if (params?.query) qs.set("query", params.query);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<GlossaryTerm[]>(`/api/v1/glossary${suffix}`);
  }

  createGlossaryTerm(payload: {
    source_term: string;
    allowed_tamil_stems: string[];
    category: string;
    preferred_tamil?: string | null;
    note: string;
    is_active?: boolean;
  }): Promise<GlossaryTerm> {
    return this.request<GlossaryTerm>("/api/v1/glossary", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  updateGlossaryTerm(
    termId: number,
    payload: Partial<{
      source_term: string;
      allowed_tamil_stems: string[];
      category: string;
      preferred_tamil: string | null;
      note: string;
      is_active: boolean;
    }>
  ): Promise<GlossaryTerm> {
    return this.request<GlossaryTerm>(`/api/v1/glossary/${termId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }

  deleteGlossaryTerm(termId: number): Promise<void> {
    return this.request<void>(`/api/v1/glossary/${termId}`, { method: "DELETE" });
  }

  // Translation Memory
  searchTranslationMemory(payload: {
    source_content: string;
    source_subject?: string;
    category?: string;
    channel?: ChannelType;
    min_similarity?: number;
    limit?: number;
  }): Promise<TranslationMemoryMatch[]> {
    return this.request<TranslationMemoryMatch[]>("/api/v1/translation-memory/search", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }
}
