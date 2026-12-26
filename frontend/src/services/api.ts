import type {
  ChannelType,
  DashboardStats,
  GlossaryTerm,
  PreviewResponse,
  Template,
  TemplateVersion,
  ToneType,
  Translation,
  TranslationMemoryMatch,
} from "../types/api";

export class ApiClient {
  private baseUrl: string;
  private apiKey: string;

  constructor(apiKey: string, baseUrl = "") {
    this.apiKey = apiKey.trim();
    this.baseUrl = baseUrl.replace(/\/$/, "");
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    if (!this.apiKey) {
      throw new Error("Enter your X-API-Key in the top bar first.");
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
      throw new Error(
        `HTTP ${res.status}: ${typeof detail === "string" ? detail : JSON.stringify(detail)}`
      );
    }
    return parsed as T;
  }

  getDashboardStats(): Promise<DashboardStats> {
    return this.request<DashboardStats>("/api/v1/dashboard/stats");
  }

  listTemplates(params?: {
    query?: string;
    channel?: string;
    stale_only?: boolean;
  }): Promise<Template[]> {
    const qs = new URLSearchParams();
    if (params?.query) qs.set("query", params.query);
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
      use_tm?: boolean;
      context?: {
        category?: string;
        notification_type?: string;
        tone?: ToneType;
        description?: string;
      };
    }
  ): Promise<Translation> {
    return this.request<Translation>(
      `/api/v1/templates/${encodeURIComponent(String(identifier))}/translate`,
      { method: "POST", body: JSON.stringify(payload) }
    );
  }

  editTranslation(
    translationId: number,
    payload: { translated_content: string; translated_subject?: string; actor?: string }
  ): Promise<Translation> {
    return this.request<Translation>(`/api/v1/translations/${translationId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }

  approveTranslation(translationId: number, actor = "react_ui"): Promise<Translation> {
    return this.request<Translation>(`/api/v1/translations/${translationId}/approve`, {
      method: "POST",
      body: JSON.stringify({ actor }),
    });
  }

  rejectTranslation(translationId: number, actor = "react_ui"): Promise<Translation> {
    return this.request<Translation>(`/api/v1/translations/${translationId}/reject`, {
      method: "POST",
      body: JSON.stringify({ actor }),
    });
  }

  previewTemplate(
    identifier: string | number,
    payload: { sample_vars: Record<string, string>; translation_id?: number | null }
  ): Promise<PreviewResponse> {
    return this.request<PreviewResponse>(
      `/api/v1/templates/${encodeURIComponent(String(identifier))}/preview`,
      { method: "POST", body: JSON.stringify(payload) }
    );
  }

  listGlossary(category?: string): Promise<GlossaryTerm[]> {
    const suffix = category ? `?category=${encodeURIComponent(category)}` : "";
    return this.request<GlossaryTerm[]>(`/api/v1/glossary${suffix}`);
  }

  createGlossaryTerm(payload: {
    source_term: string;
    allowed_tamil_stems: string[];
    category: string;
    note: string;
  }): Promise<GlossaryTerm> {
    return this.request<GlossaryTerm>("/api/v1/glossary", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  toggleGlossaryTerm(termId: number, isActive: boolean): Promise<GlossaryTerm> {
    return this.request<GlossaryTerm>(`/api/v1/glossary/${termId}`, {
      method: "PUT",
      body: JSON.stringify({ is_active: isActive }),
    });
  }

  deleteGlossaryTerm(termId: number): Promise<void> {
    return this.request<void>(`/api/v1/glossary/${termId}`, { method: "DELETE" });
  }

  searchTranslationMemory(sourceContent: string, sourceSubject = ""): Promise<TranslationMemoryMatch[]> {
    return this.request<TranslationMemoryMatch[]>("/api/v1/translation-memory/search", {
      method: "POST",
      body: JSON.stringify({ source_content: sourceContent, source_subject: sourceSubject }),
    });
  }
}
