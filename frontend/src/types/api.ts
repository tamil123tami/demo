export type ChannelType = "sms" | "push" | "email";
export type ToneType = "neutral" | "formal" | "friendly";

export interface ValidationIssue {
  code: string;
  severity: "error" | "warning";
  message: string;
  details: Record<string, unknown>;
}

export interface Template {
  id: number;
  template_key: string;
  name: string;
  category: string;
  notification_type: string;
  tone: ToneType;
  context_description: string;
  channel: ChannelType;
  source_language: string;
  current_version: number;
  subject: string;
  content: string;
  content_hash: string;
  brand_names: string[];
  sample_vars: Record<string, string>;
  created_at: string;
  updated_at: string;
}

export interface TemplateVersion {
  id: number;
  version_number: number;
  subject: string;
  content: string;
  content_hash: string;
  created_at: string;
}

export interface Translation {
  id: number;
  template_id: number;
  source_version: number;
  target_language: string;
  channel: ChannelType;
  translated_subject: string;
  translated_content: string;
  model_name: string;
  status: string;
  is_stale: boolean;
  validation_passed: boolean;
  validation_errors: ValidationIssue[];
  validation_warnings: ValidationIssue[];
  context_used: Record<string, unknown>;
  tm_hit: boolean;
  tm_similarity: number | null;
  tm_source_translation_id: number | null;
  reviewed_by: string | null;
  review_notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface PreviewResponse {
  template_key: string;
  source_version: number;
  translation_id: number;
  channel: ChannelType;
  status: string;
  is_stale: boolean;
  english_subject: string;
  tamil_subject: string;
  rendered_english_subject: string;
  rendered_tamil_subject: string;
  english_template: string;
  tamil_template: string;
  rendered_english: string;
  rendered_tamil: string;
  char_count: number;
  subject_char_count: number;
  sms_parts: number | null;
  subject_limit: number | null;
  body_limit: number | null;
  validation_passed: boolean;
  validation_errors: ValidationIssue[];
  validation_warnings: ValidationIssue[];
}

export interface GlossaryTerm {
  id: number;
  source_term: string;
  category: string;
  allowed_tamil_stems: string[];
  preferred_tamil: string | null;
  note: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface TranslationMemoryMatch {
  source_translation_id: number;
  source_template_key: string;
  source_version: number;
  source_english: string;
  source_subject: string;
  translated_content: string;
  translated_subject: string;
  original_model_name: string;
  similarity: number;
  match_type: "exact" | "fuzzy";
  same_category: boolean;
  same_channel: boolean;
}

export interface DashboardStats {
  total_templates: number;
  total_translations: number;
  approved_translations: number;
  pending_review: number;
  rejected_translations: number;
  stale_translations: number;
  tm_hits: number;
  glossary_terms: number;
  jobs_total: number;
  jobs_completed: number;
}
