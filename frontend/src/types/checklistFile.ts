export type ChecklistColumnMapping = Record<string, string | null>

export interface ChecklistFileAnalysis {
  recommended_import_strategy?: string
  confidence?: 'high' | 'medium' | 'low' | string
  confidence_reasons?: string[]
  recommended_sheets?: string[]
  canonical_sheet?: string | null
  enrichment_sheets?: string[]
  teams_enrichment_used?: boolean
  inferred_mapping?: ChecklistColumnMapping
  inferred_section_structure?: {
    section_count?: number
    strategy?: string
  }
  detected_metadata?: Record<string, string | null>
  counts_by_group?: Record<string, number>
  unique_row_count?: number
  duplicate_row_count?: number
  skipped_note_count?: number
  skipped_blank_count?: number
  warnings?: string[]
  requires_user_input?: boolean
  specific_questions?: string[]
  sample_cards?: Array<Record<string, string | null>>
  sheet_names?: string[]
  recognition_report?: {
    overall_confidence?: string
    recognized_workbook_type?: string | null
    canonical_sheets?: string[]
    enrichment_sheets?: string[]
    section_count?: number
    warnings?: string[]
    recommendations?: string[]
    pattern_match?: string | null
  } | null
  recognized_workbook_type?: string | null
}

export interface ChecklistFilePreview {
  card_set_id: string
  import_token: string
  file_name: string
  file_type: string
  sheet_names: string[]
  selected_sheet: string
  detected_header_row: number
  detected_columns: string[]
  sample_rows: Array<Record<string, string | null>>
  row_count_estimate: number
  suggested_column_mapping: ChecklistColumnMapping
  warnings: string[]
  already_imported: boolean
  existing_card_count: number | null
  checksum?: string | null
  analysis?: ChecklistFileAnalysis | null
}

export interface ChecklistFileSheetPreview {
  sheet_name: string
  header_row: number
  detected_columns: string[]
  suggested_column_mapping: ChecklistColumnMapping
  sample_rows: Array<Record<string, string | null>>
  row_count_estimate: number
}

export interface ChecklistFileDryRun {
  card_set_id: string
  import_mode: string
  duplicate_behavior: string
  rows_read: number
  rows_valid: number
  rows_skipped: number
  new_rows: number
  updated_rows: number
  duplicate_rows: number
  ambiguous_rows: number
  invalid_rows: number
  unique_checklist_entries: number
  metadata_suggestions: Record<string, string | null>
  warnings: string[]
  preview_rows: Array<Record<string, string | null>>
}

export interface ChecklistFileImportResult {
  card_set_id: string
  catalog_set_id: string | null
  cards_imported: number
  cards_updated: number
  cards_skipped: number
  checklist_card_count: number
  checklist_imported_at: string | null
  checklist_last_refreshed_at: string | null
  import_mode: string
  links_preserved: number
  links_lost: number
  warnings: string[]
  provenance: Record<string, unknown>
  external_call_made: boolean
}

export const CHECKLIST_TARGET_FIELDS: Array<{
  key: string
  label: string
  required?: boolean
  recommended?: boolean
}> = [
  { key: 'card_number', label: 'Card number', recommended: true },
  { key: 'player_name', label: 'Player', recommended: true },
  { key: 'team', label: 'Team', recommended: true },
  { key: 'subset', label: 'Subset', recommended: true },
  { key: 'parallel', label: 'Parallel', recommended: true },
  { key: 'sport', label: 'Sport' },
  { key: 'year', label: 'Year' },
  { key: 'manufacturer', label: 'Manufacturer' },
  { key: 'brand', label: 'Brand' },
  { key: 'image_url', label: 'Image URL' },
  { key: 'notes', label: 'Notes' },
  { key: 'source_record_id', label: 'Source ID' },
]

export function mappingIsValid(mapping: ChecklistColumnMapping): boolean {
  return Boolean(mapping.card_number || mapping.player_name)
}

export function formatChecklistSourceLabel(args: {
  sourceType?: string | null
  fileName?: string | null
  importedAt?: string | null
  cardCount?: number | null
}): string | null {
  if (args.sourceType === 'file' && args.fileName) {
    const when = args.importedAt
      ? new Date(args.importedAt).toLocaleDateString()
      : null
    const count =
      args.cardCount != null ? `${args.cardCount} cards` : null
    return ['Uploaded file: ' + args.fileName, when ? `Imported: ${when}` : null, count]
      .filter(Boolean)
      .join(' · ')
  }
  if (args.sourceType === 'cardsight') {
    return 'Checklist source: CardSight'
  }
  return null
}

export function shouldOpenAdvanced(analysis?: ChecklistFileAnalysis | null): boolean {
  if (!analysis) return true
  return analysis.confidence === 'low'
}

export function detectedSetTitle(analysis?: ChecklistFileAnalysis | null, fileName?: string): string {
  const meta = analysis?.detected_metadata ?? {}
  const parts = [meta.year, meta.manufacturer, meta.brand, meta.sport]
    .filter(Boolean)
    .join(' ')
  if (parts) return parts
  return fileName?.replace(/\.[^.]+$/, '').replace(/[-_]+/g, ' ') || 'Checklist'
}
