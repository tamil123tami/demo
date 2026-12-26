import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { HighlightedText } from "../components/HighlightedText";
import { ApiClient } from "../services/api";
import { GlossaryPage } from "../pages/GlossaryPage";
import { JobsPage } from "../pages/JobsPage";
import { MemoryPage } from "../pages/MemoryPage";
import { PreviewPage } from "../pages/PreviewPage";
import { ProjectsPage } from "../pages/ProjectsPage";
import { TemplateEditorPage } from "../pages/TemplateEditorPage";
import { TemplatesPage } from "../pages/TemplatesPage";
import type {
  DashboardStats,
  GlossaryTerm,
  Project,
  ProjectApiKeyMetadata,
  Template,
  Translation,
  TranslationJob,
} from "../types/api";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(body === null ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const SAMPLE_PROJECT_ALPHA: Project = {
  id: 1,
  project_key: "default",
  name: "Default Workspace",
  description: "Primary tenant",
  owner_id: null,
  created_at: "2026-12-26T00:00:00Z",
};

const SAMPLE_PROJECT_BETA: Project = {
  id: 2,
  project_key: "fintech_app",
  name: "Fintech App",
  description: "Secondary tenant",
  owner_id: null,
  created_at: "2026-12-26T01:00:00Z",
};

const SAMPLE_TEMPLATE: Template = {
  id: 10,
  project_id: 1,
  template_key: "order_paid",
  name: "Order Paid",
  category: "fintech",
  notification_type: "payment_success",
  tone: "formal",
  context_description: "Successful payment alert",
  channel: "sms",
  source_language: "en",
  current_version: 1,
  subject: "",
  content: "PayFlow: {user_name}, refund for TXN99812 is ₹{amount}.",
  content_hash: "abc",
  brand_names: ["PayFlow"],
  sample_vars: { user_name: "Arun", amount: "500" },
  created_at: "2026-12-26T00:00:00Z",
  updated_at: "2026-12-26T00:00:00Z",
};

const INVALID_TRANSLATION: Translation = {
  id: 101,
  template_id: 10,
  source_version: 1,
  target_language: "ta",
  channel: "sms",
  translated_subject: "",
  translated_content: "கட்டணம் ₹{amount}",
  model_name: "indictrans2-1B",
  status: "pending_review",
  is_stale: false,
  validation_passed: false,
  validation_errors: [
    {
      code: "placeholder_integrity",
      severity: "error",
      message: "Missing {user_name}.",
      details: {},
    },
  ],
  validation_warnings: [],
  context_used: {},
  tm_hit: false,
  tm_similarity: null,
  tm_source_translation_id: null,
  reviewed_by: null,
  review_notes: null,
  created_at: "2026-12-26T00:05:00Z",
  updated_at: "2026-12-26T00:05:00Z",
};

const VALID_TRANSLATION: Translation = {
  ...INVALID_TRANSLATION,
  id: 102,
  translated_content: "PayFlow: {user_name}, TXN99812 பணம் திரும்ப ₹{amount}.",
  validation_passed: true,
  validation_errors: [],
  validation_warnings: [],
};

const SAMPLE_GLOSSARY: GlossaryTerm = {
  id: 1,
  source_term: "refund",
  category: "global",
  allowed_tamil_stems: ["பணம் திரும்ப", "ரீஃபண்ட"],
  preferred_tamil: "பணம் திரும்ப",
  note: "Use explicit refund wording",
  is_active: true,
  created_at: "2026-12-26T00:00:00Z",
  updated_at: "2026-12-26T00:00:00Z",
};

describe("TamilNotify Phase 6 Dashboard", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("handles empty state, API errors cleanly, and project switching", async () => {
    let activeKeySeen = "";
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const headers = new Headers(init?.headers);
      activeKeySeen = headers.get("X-API-Key") ?? "";

      if (activeKeySeen === "bad-key") {
        return jsonResponse({ detail: "Invalid or missing API key." }, 401);
      }

      if (url === "/api/v1/dashboard/stats") {
        const stats: DashboardStats =
          activeKeySeen === "beta-key"
            ? {
                project_key: "fintech_app",
                total_templates: 1,
                total_translations: 1,
                approved_translations: 1,
                pending_review: 0,
                rejected_translations: 0,
                stale_translations: 0,
                tm_hits: 0,
                glossary_terms: 0,
                jobs_total: 0,
                jobs_completed: 0,
              }
            : {
                project_key: "default",
                total_templates: 1,
                total_translations: 2,
                approved_translations: 0,
                pending_review: 2,
                rejected_translations: 0,
                stale_translations: 0,
                tm_hits: 0,
                glossary_terms: 1,
                jobs_total: 0,
                jobs_completed: 0,
              };
        return jsonResponse(stats);
      }
      if (url === "/api/v1/projects") {
        return jsonResponse(
          activeKeySeen === "beta-key"
            ? [SAMPLE_PROJECT_BETA]
            : [SAMPLE_PROJECT_ALPHA, SAMPLE_PROJECT_BETA]
        );
      }
      if (url.startsWith("/api/v1/templates/order_paid/translations")) {
        return jsonResponse([INVALID_TRANSLATION, VALID_TRANSLATION]);
      }
      if (url.startsWith("/api/v1/templates/order_paid/versions")) {
        return jsonResponse([]);
      }
      if (url.startsWith("/api/v1/templates")) {
        return jsonResponse([SAMPLE_TEMPLATE]);
      }
      if (url.startsWith("/api/v1/glossary")) {
        return jsonResponse(activeKeySeen === "beta-key" ? [] : [SAMPLE_GLOSSARY]);
      }
      if (url.startsWith("/api/v1/jobs")) {
        return jsonResponse([]);
      }
      if (url.endsWith("/keys")) {
        return jsonResponse([]);
      }
      return jsonResponse({ detail: "Not found" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    const user = userEvent.setup();
    render(<App />);

    // Initial empty state
    expect(screen.getByText(/No translation activity yet/i)).toBeInTheDocument();

    // API error (401)
    const keyInput = screen.getByPlaceholderText("Enter X-API-Key");
    await user.type(keyInput, "bad-key");
    await user.click(screen.getByRole("button", { name: /Connect \/ Refresh/i }));
    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/HTTP 401/i);
    });

    // Valid connect
    await user.clear(keyInput);
    await user.type(keyInput, "alpha-key");
    await user.click(screen.getByRole("button", { name: /Connect \/ Refresh/i }));
    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/Connected to 'default'/i);
    });
    expect(screen.getByText("Failed Validations")).toBeInTheDocument();

    // Switch project context on Projects & Keys page
    await user.click(screen.getByRole("button", { name: "Projects & Keys" }));
    const switchInput = screen.getByPlaceholderText(/Paste project X-API-Key/i);
    await user.type(switchInput, "beta-key");
    await user.click(screen.getByRole("button", { name: /Switch Project Context/i }));
    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/Connected to 'fintech_app'/i);
    });
  });

  it("supports API key creation with one-time secret display and revocation", async () => {
    const keysState: ProjectApiKeyMetadata[] = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/v1/projects/1/keys" && (!init?.method || init.method === "GET")) {
        return jsonResponse(keysState);
      }
      if (url === "/api/v1/projects/1/keys" && init?.method === "POST") {
        const meta: ProjectApiKeyMetadata = {
          id: 9,
          project_id: 1,
          user_id: null,
          name: "ci-runner",
          key_prefix: "tn_live_abc12",
          is_active: true,
          revoked_at: null,
          last_used_at: null,
          created_at: "2026-12-26T00:00:00Z",
        };
        keysState.push(meta);
        return jsonResponse({ key: meta, plaintext_key: "tn_live_abc12_secret_once" }, 201);
      }
      if (url === "/api/v1/projects/1/keys/9/revoke" && init?.method === "POST") {
        keysState[0] = { ...keysState[0], is_active: false, revoked_at: "2026-12-26T01:00:00Z" };
        return jsonResponse(keysState[0]);
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    const user = userEvent.setup();
    const statusSpy = vi.fn();
    render(
      <ProjectsPage
        api={new ApiClient("admin-key")}
        projects={[SAMPLE_PROJECT_ALPHA]}
        activeProjectKey="default"
        onRefreshProjects={vi.fn(async () => {})}
        onSwitchApiKey={vi.fn(async () => {})}
        onStatus={statusSpy}
      />
    );

    await user.type(screen.getByPlaceholderText(/Key label/i), "ci-runner");
    await user.click(screen.getByRole("button", { name: /\+ Generate API Key/i }));
    await waitFor(() => {
      expect(screen.getByText("tn_live_abc12_secret_once")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "Revoke" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Revoke Key" }));

    await waitFor(() => {
      expect(screen.getByText("revoked")).toBeInTheDocument();
    });
  });

  it("manages templates (create & confirm delete)", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/v1/templates" && init?.method === "POST") {
        return jsonResponse(SAMPLE_TEMPLATE, 201);
      }
      if (url.startsWith("/api/v1/templates/order_paid") && init?.method === "DELETE") {
        return new Response(null, { status: 204 });
      }
      return jsonResponse([]);
    });
    vi.stubGlobal("fetch", fetchMock);

    const user = userEvent.setup();
    const changedSpy = vi.fn(async () => {});
    render(
      <TemplatesPage
        api={new ApiClient("k")}
        templates={[SAMPLE_TEMPLATE]}
        selectedTemplate={SAMPLE_TEMPLATE}
        versions={[]}
        translations={[INVALID_TRANSLATION]}
        onSelectTemplate={vi.fn(async () => {})}
        onTemplatesChanged={changedSpy}
        onOpenEditor={vi.fn(async () => {})}
        onStatus={vi.fn()}
      />
    );

    expect(screen.getByText("VALIDATION FAILED")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Delete" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Delete Template" }));
    await waitFor(() => {
      expect(changedSpy).toHaveBeenCalled();
    });
  });

  it("highlights tokens, surfaces validation errors, and blocks approval until valid", async () => {
    render(
      <HighlightedText
        text="PayFlow: {user_name}, TXN99812"
        brandNames={["PayFlow"]}
      />
    );
    expect(screen.getByText("{user_name}")).toBeInTheDocument();
    expect(screen.getByText("PayFlow")).toBeInTheDocument();
    expect(screen.getByText("TXN99812")).toBeInTheDocument();

    const approveMock = vi.fn(async () => jsonResponse({ ...VALID_TRANSLATION, status: "approved" }));
    vi.stubGlobal("fetch", approveMock);

    const user = userEvent.setup();
    const { rerender } = render(
      <TemplateEditorPage
        api={new ApiClient("k")}
        templates={[SAMPLE_TEMPLATE]}
        selectedTemplate={SAMPLE_TEMPLATE}
        translations={[INVALID_TRANSLATION]}
        glossary={[SAMPLE_GLOSSARY]}
        onSelectTemplate={vi.fn(async () => {})}
        onTemplateSaved={vi.fn(async () => {})}
        onRefreshTranslations={vi.fn(async () => {})}
        onStatus={vi.fn()}
      />
    );

    // Disabled when validation errors exist
    expect(screen.getByText(/Missing \{user_name\}/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve" })).toBeDisabled();

    // Enabled when valid translation selected
    rerender(
      <TemplateEditorPage
        api={new ApiClient("k")}
        templates={[SAMPLE_TEMPLATE]}
        selectedTemplate={SAMPLE_TEMPLATE}
        translations={[VALID_TRANSLATION]}
        glossary={[SAMPLE_GLOSSARY]}
        onSelectTemplate={vi.fn(async () => {})}
        onTemplateSaved={vi.fn(async () => {})}
        onRefreshTranslations={vi.fn(async () => {})}
        onStatus={vi.fn()}
      />
    );
    const approveBtn = screen.getByRole("button", { name: "Approve" });
    expect(approveBtn).toBeEnabled();
    await user.click(approveBtn);
    await waitFor(() => {
      expect(approveMock).toHaveBeenCalledTimes(1);
    });
  });

  it("handles async job result inspection and retrying failed jobs", async () => {
    const failedJob: TranslationJob = {
      id: 5,
      project_id: 1,
      template_id: 10,
      translation_id: null,
      target_language: "ta",
      channel: "sms",
      status: "failed",
      model_name: "indictrans2-1B",
      error_message: "CUDA error [REDACTED]",
      latency_ms: 42.1,
      created_at: "2026-12-26T00:00:00Z",
      completed_at: "2026-12-26T00:00:01Z",
    };
    const doneJob: TranslationJob = {
      ...failedJob,
      id: 6,
      status: "completed",
      translation_id: 102,
      error_message: "",
    };

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/v1/jobs/5/retry" && init?.method === "POST") {
        return jsonResponse({ ...failedJob, status: "queued", error_message: "" }, 202);
      }
      if (url === "/api/v1/jobs/6/result") {
        return jsonResponse({ job: doneJob, translation: VALID_TRANSLATION });
      }
      return jsonResponse([]);
    });
    vi.stubGlobal("fetch", fetchMock);

    const user = userEvent.setup();
    const refreshJobs = vi.fn(async () => {});
    render(
      <JobsPage
        api={new ApiClient("k")}
        templates={[SAMPLE_TEMPLATE]}
        jobs={[failedJob, doneJob]}
        onRefreshJobs={refreshJobs}
        onOpenTemplateEditor={vi.fn(async () => {})}
        onStatus={vi.fn()}
      />
    );

    expect(screen.getByText("CUDA error [REDACTED]")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry Job" }));
    await waitFor(() => {
      expect(refreshJobs).toHaveBeenCalled();
    });

    await user.click(screen.getByRole("button", { name: "View Result" }));
    await waitFor(() => {
      expect(screen.getByText(/Job #6 Result/i)).toBeInTheDocument();
    });
  });

  it("supports glossary CRUD (add, edit, confirm delete) and revalidation notice", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/v1/glossary" && init?.method === "POST") {
        return jsonResponse({ ...SAMPLE_GLOSSARY, id: 2, source_term: "invoice" }, 201);
      }
      if (url === "/api/v1/glossary/1" && init?.method === "PUT") {
        return jsonResponse({ ...SAMPLE_GLOSSARY, note: "Updated note" });
      }
      if (url === "/api/v1/glossary/1" && init?.method === "DELETE") {
        return new Response(null, { status: 204 });
      }
      return jsonResponse([]);
    });
    vi.stubGlobal("fetch", fetchMock);

    const user = userEvent.setup();
    const refreshGlossary = vi.fn(async () => {});
    render(
      <GlossaryPage
        api={new ApiClient("k")}
        glossary={[SAMPLE_GLOSSARY]}
        onRefreshGlossary={refreshGlossary}
        onStatus={vi.fn()}
      />
    );

    expect(screen.getByText(/Revalidation policy:/i)).toBeInTheDocument();

    // Edit existing rule
    await user.click(screen.getByRole("button", { name: "Edit" }));
    const noteInput = screen.getByLabelText("Edit note");
    await user.clear(noteInput);
    await user.type(noteInput, "Updated note");
    await user.click(screen.getByRole("button", { name: "Save Term" }));
    await waitFor(() => {
      expect(refreshGlossary).toHaveBeenCalledTimes(1);
    });

    // Delete with confirmation dialog
    await user.click(screen.getByRole("button", { name: "Delete" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Delete Term" }));
    await waitFor(() => {
      expect(refreshGlossary).toHaveBeenCalledTimes(2);
    });
  });

  it("renders Translation Memory search results and Preview / Runtime fetch", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/v1/translation-memory/search") {
        return jsonResponse([
          {
            source_translation_id: 102,
            source_template_key: "order_paid",
            source_version: 1,
            source_english: "Order shipped.",
            source_subject: "",
            translated_content: "ஆர்டர் அனுப்பப்பட்டது.",
            translated_subject: "",
            original_model_name: "indictrans2-1B",
            similarity: 1.0,
            match_type: "exact",
            same_category: true,
            same_channel: true,
          },
        ]);
      }
      if (url.endsWith("/preview")) {
        return jsonResponse({
          template_key: "order_paid",
          source_version: 1,
          translation_id: 102,
          channel: "sms",
          status: "approved",
          is_stale: false,
          english_subject: "",
          tamil_subject: "",
          rendered_english_subject: "",
          rendered_tamil_subject: "",
          english_template: "Pay ₹{amount}",
          tamil_template: "₹{amount} செலுத்தவும்",
          rendered_english: "Pay ₹500",
          rendered_tamil: "₹500 செலுத்தவும்",
          char_count: 16,
          subject_char_count: 0,
          sms_parts: 1,
          subject_limit: null,
          body_limit: 70,
          validation_passed: true,
          validation_errors: [],
          validation_warnings: [],
        });
      }
      if (url.endsWith("/runtime")) {
        return jsonResponse({
          template_key: "order_paid",
          source_version: 1,
          target_language: "ta",
          channel: "sms",
          translation_id: 102,
          translated_subject: "",
          rendered_subject: "",
          translated_content: "₹{amount} செலுத்தவும்",
          rendered_content: "₹500 செலுத்தவும்",
        });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    const user = userEvent.setup();
    render(<MemoryPage api={new ApiClient("k")} activeProjectKey="default" onStatus={vi.fn()} />);
    await user.type(screen.getByLabelText("English source query"), "Order shipped.");
    await user.click(screen.getByRole("button", { name: /Search Project Translation Memory/i }));
    await waitFor(() => {
      expect(screen.getByText(/EXACT · 100%/i)).toBeInTheDocument();
      expect(screen.getByText("ஆர்டர் அனுப்பப்பட்டது.")).toBeInTheDocument();
    });

    render(
      <PreviewPage
        api={new ApiClient("k")}
        templates={[SAMPLE_TEMPLATE]}
        selectedTemplate={SAMPLE_TEMPLATE}
        translations={[VALID_TRANSLATION]}
        onSelectTemplate={vi.fn(async () => {})}
        onStatus={vi.fn()}
      />
    );
    await user.click(screen.getByRole("button", { name: /Render Side-by-Side/i }));
    await waitFor(() => {
      expect(screen.getByText("Pay ₹500")).toBeInTheDocument();
    });
    await user.click(screen.getByRole("button", { name: /Fetch Production Runtime/i }));
    await waitFor(() => {
      expect(screen.getByText(/Production Runtime Response/i)).toBeInTheDocument();
    });
  });
});
