import type { Sport } from './card'

export interface CatalogSet {
  id: string
  sport: Sport
  season: string
  year: number | null
  manufacturer: string
  product_name: string
  release_name: string | null
  source_name: string
  source_url: string | null
  source_date: string | null
  imported_at: string
  created_at: string
  updated_at: string
  card_count: number
}

export interface CatalogSetCard {
  id: string
  catalog_set_id: string
  sport: Sport
  season: string
  manufacturer: string
  product_name: string
  card_number: string
  player_name: string
  team: string | null
  subset: string | null
  parallel: string | null
  rookie_card: boolean
  autograph: boolean
  memorabilia: boolean
  variation: string | null
  notes: string | null
  source_record_id: string | null
  created_at: string
  updated_at: string
}

export interface ImportRowError {
  row_number: number
  message: string
  raw?: Record<string, string> | null
}

export interface CatalogImportSummary {
  valid: number
  invalid: number
  duplicate: number
  inserted: number
  skipped: number
  errors: ImportRowError[]
  dry_run: boolean
  confirmed: boolean
  integration_run_id?: string | null
  received_count?: number
  warning_count?: number
  failed_count?: number
}

export interface CatalogCsvSchema {
  columns: string[]
  required: string[]
  notes: string
}
