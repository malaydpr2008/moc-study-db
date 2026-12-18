export interface ProblemDetail {
  type?: string;
  title?: string;
  status: number;
  detail: string;
}

export interface RoleOut {
  id: string;
  slug: "super_admin" | "ingestion_operator" | "subject_expert" | "reviewer" | string;
  name: string;
  description: string;
  capabilities: string[];
  is_system: boolean;
}

export interface ScopeAssignmentOut {
  id: string;
  user_id: string;
  role_slug: string;
  role_name: string;
  taxonomy_node_id: string | null;
  taxonomy_node_code: string | null;
  taxonomy_node_name: string | null;
  course_id: string | null;
  can_self_publish: boolean;
  expires_at: string | null;
  granted_by_email: string | null;
  revoked_at: string | null;
  revoked_by_email: string | null;
  notes: string;
  is_active: boolean;
  created_at: string;
}

export interface StudioMeOut {
  id: string;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  is_active: boolean;
  is_superuser: boolean;
  is_super_admin: boolean;
  capabilities: string[];
  assignments: ScopeAssignmentOut[];
}

export interface StudioUserOut {
  id: string;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  is_active: boolean;
  is_staff: boolean;
  is_superuser: boolean;
  is_super_admin: boolean;
  date_joined: string;
  assignments: ScopeAssignmentOut[];
}

export interface StudioUserListOut {
  items: StudioUserOut[];
  total: number;
  limit: number;
  offset: number;
}

export interface AuditLogOut {
  id: string;
  actor_id: string | null;
  actor_email: string;
  action: string;
  target_type: string;
  target_id: string | null;
  metadata: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}

export interface AuditLogListOut {
  items: AuditLogOut[];
  total: number;
  limit: number;
  offset: number;
}

export interface TaxonomyNodeOut {
  id: string;
  parent_id: string | null;
  kind: string;
  slug: string;
  code: string;
  name_en: string;
  name_hi: string;
  name: string;
  sort_order: number;
  is_active: boolean;
  children?: TaxonomyNodeOut[];
}

export interface SourceBookOut {
  id: string;
  slug: string;
  title: string;
  subtitle: string;
  authors: string[];
  publisher: string;
  edition: string;
  publication_year: number | null;
  isbn: string;
  languages: string[];
  primary_lang: string;
  page_count: number;
  license: string;
  visibility: "internal_only" | "public_open";
  status: "draft" | "imported" | "in_review" | "verified" | "archived";
  metadata: Record<string, unknown>;
  taxonomy_codes: string[];
  chapter_count: number;
  chunk_count: number;
  verified_chunk_count?: number;
  created_at: string;
  updated_at: string;
}

export interface BookChapterOut {
  id: string;
  book_id: string;
  chapter_number: number;
  slug: string;
  title_en: string;
  title_hi: string;
  page_start: number | null;
  page_end: number | null;
  sort_order: number;
  summary: string;
  metadata: Record<string, unknown>;
  chunk_count: number;
}

export interface SourceBookDetailOut extends SourceBookOut {
  chapters: BookChapterOut[];
}

export interface TopicChunkOut {
  id: string;
  book_id: string;
  chapter_id: string | null;
  slug: string;
  sort_order: number;
  version: number;
  title_en: string;
  title_hi: string;
  heading_path: string[];
  page_start: number | null;
  page_end: number | null;
  language: string;
  body_markdown: string;
  blocks: Record<string, unknown>[];
  metadata: Record<string, unknown>;
  search_aliases: string[];
  tag_slugs: string[];
  visibility: "internal_only" | "public_open";
  difficulty: string;
  has_formulas: boolean;
  has_examples: boolean;
  status: "draft" | "needs_review" | "verified" | "archived";
  created_at: string;
  updated_at: string;
}

export interface BookPageOut {
  id: string;
  book_id: string;
  page_number: number;
  page_image_id: string | null;
  page_image_url: string | null;
  is_verified: boolean;
}

export interface RevisionOut {
  id: string;
  entity_type: string;
  entity_id: string;
  version: number;
  diff: Record<string, { before: unknown; after: unknown }>;
  snapshot: Record<string, unknown>;
  edited_by_id: string | null;
  edited_by_email: string | null;
  reason: string;
  created_at: string;
}

export interface ImportJobOut {
  id: string;
  book_id: string;
  book_slug: string;
  source_format: string;
  status: string;
  progress_items: number;
  total_items: number;
  warnings_count: number;
  warnings: string[];
  source_checksum: string;
  error_log: string;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface ChunkSplitOut {
  left_chunk: TopicChunkOut;
  right_chunk: TopicChunkOut;
}

export interface ChunkMergeOut {
  merged_chunk: TopicChunkOut;
  archived_chunk_id: string;
}
