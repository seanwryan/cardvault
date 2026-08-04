export interface CardSetSearchItem {
  id: string | null
  provider: string
  provider_set_id: string | null
  provider_release_id: string | null
  display_name: string
  canonical_name: string | null
  year: string | null
  sport: string | null
  league: string | null
  manufacturer: string | null
  brand: string | null
  set_name: string | null
  release_name: string | null
  expected_card_count: number | null
  image_url: string | null
  is_local: boolean
  result_kind: string
  provider_metadata?: Record<string, unknown> | null
  catalog_set_id?: string | null
  checklist_card_count?: number | null
  checklist_imported?: boolean
}

export interface CardSetSearchResponse {
  items: CardSetSearchItem[]
  provider: string
  cached: boolean
  external_call_made: boolean
  budget_remaining: number | null
  warning: string | null
}

export interface CreateCollectionFromCardSetPayload {
  parent_id?: string | null
  provider: string
  provider_set_id?: string | null
  provider_release_id?: string | null
  display_name: string
  year?: string | null
  sport?: string | null
  league?: string | null
  manufacturer?: string | null
  brand?: string | null
  set_name?: string | null
  release_name?: string | null
  expected_card_count?: number | null
  image_url?: string | null
  provider_metadata?: Record<string, unknown> | null
  description?: string | null
}

export interface CreateCollectionFromManualSetPayload {
  parent_id?: string | null
  display_name: string
  year?: string | null
  sport?: string | null
  league?: string | null
  manufacturer?: string | null
  brand?: string | null
  expected_card_count?: number | null
  description?: string | null
}

export interface CardSetUpdatePayload {
  display_name?: string | null
  year?: string | null
  sport?: string | null
  league?: string | null
  manufacturer?: string | null
  brand?: string | null
  set_name?: string | null
  release_name?: string | null
  expected_card_count?: number | null
  image_url?: string | null
  description?: string | null
}

export interface CardSetEnrichmentResult {
  card_set: {
    id: string
    provider: string
    display_name: string
    year: string | null
    manufacturer: string | null
    brand: string | null
    sport: string | null
    league: string | null
    set_name: string | null
    release_name: string | null
    expected_card_count: number | null
  }
  before: Record<string, unknown>
  after: Record<string, unknown>
  provider_response_fields: Record<string, unknown>
  normalized: Record<string, unknown>
  changed_fields: string[]
  external_call_made: boolean
  skipped: boolean
  skip_reason: string | null
}
