export interface ChecklistVariant {
  id?: string | null
  card_set_id?: string | null
  checklist_group_id?: string | null
  name: string
  variant_type?: string
  serial_limit: number | null
  one_of_one: boolean
  is_standard?: boolean
  sort_order: number
  source_heading?: string | null
  raw_line?: string | null
  odds_text?: string | null
  source?: string | null
}

export interface ChecklistVariantListResponse {
  card_set_id: string
  checklist_group_id: string
  items: ChecklistVariant[]
  count: number
}

export interface CombinedImportPreview {
  checklist_entries_found: number
  checklist_groups_found: number
  master_list_groups_matched: number
  variant_definitions_found: number
  groups_needing_review: number
  warnings: string[]
  master_list_present: boolean
  /** Uncertain groups only — shown in Review Matches */
  groups: Array<{
    master_group_name: string
    category: string
    xlsx_group_name: string | null
    confidence: string
    status: string
    checklist_entries?: number | null
    master_list_rows?: number | null
    variant_count: number
    has_standard: boolean
    variants: Array<{
      name: string
      display_name?: string
      variant_type: string
      serial_limit: number | null
      one_of_one: boolean
      is_standard: boolean
    }>
    notes?: string[]
  }>
  auto_accepted_groups?: CombinedImportPreview['groups']
  all_groups?: CombinedImportPreview['groups']
  xlsx_groups: Array<{ name: string; category?: string | null; card_count: number }>
  import_token?: string | null
  status?: string | null
  ignored_line_count?: number
  ignored_diagnostics?: Array<{
    line_number: number
    raw_line: string
    classification: string
    reason?: string
  }>
  discarded_candidates?: Array<{
    line_number: number
    raw_line: string
    classification: string
    rejection_reason: string
  }>
  interpretation?: {
    interpreter_mode?: string
    ai_used?: boolean
    ambiguous_sections_sent?: number
    ignored_line_count?: number
    debug_reports?: Array<Record<string, unknown>>
  }
}

/** @deprecated Prefer ChecklistVariant — kept for parallel-definitions API compat */
export type ParallelDefinition = ChecklistVariant

export interface ParallelDefinitionPreviewResponse {
  count: number
  items: ParallelDefinition[]
}

export interface ParallelDefinitionImportResponse {
  card_set_id: string
  imported_count: number
  created_count: number
  replaced: boolean
  items: ParallelDefinition[]
}

export interface ParallelDefinitionListResponse {
  card_set_id: string
  items: ParallelDefinition[]
  count: number
}

export const PARALLEL_STANDARD_VALUE = ''
export const PARALLEL_UNKNOWN_VALUE = '__unknown_parallel__'
export const VARIANT_STANDARD_VALUE = ''
export const VARIANT_UNKNOWN_VALUE = '__unknown_variant__'
