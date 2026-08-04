export interface FastEntryResult {
  checklist_entry_id: string
  card_number: string
  player_name: string
  team?: string | null
  subset?: string | null
  parallel?: string | null
  checklist_group?: string | null
  insert_name?: string | null
  rookie_card?: boolean
  autograph?: boolean
  memorabilia?: boolean
  is_numbered?: boolean
  serial_number_limit?: number | null
  print_run_text?: string | null
  display_labels?: string[]
  source_record_id?: string | null
  already_owned: boolean
  owned_quantity: number
  owned_card_id?: string | null
  match_kind: string
  score: number
}

export interface FastEntrySearchResponse {
  collection_id: string
  checklist_imported: boolean
  query: string
  normalized_query: string
  exact_match: boolean
  ambiguous: boolean
  results: FastEntryResult[]
  message?: string | null
}

export interface FastEntryCreateResponse {
  action: 'created' | 'quantity_incremented'
  card_id: string
  checklist_entry_id: string
  card_number: string
  player_name: string
  subset?: string | null
  team?: string | null
  quantity: number
  confirmation: string
  progress: Record<string, unknown>
  unique_owned_count: number
  total_owned_copies: number
  missing_count: number
}

export interface FastEntryUndoResponse {
  action: 'deleted' | 'quantity_decremented'
  card_id?: string | null
  quantity?: number | null
  progress: Record<string, unknown>
  unique_owned_count: number
  total_owned_copies: number
  missing_count: number
}
