import type { Sport } from './card'

export interface PriceEstimateTier {
  ungraded: string | null
  psa_8: string | null
  psa_9: string | null
  psa_10: string | null
  currency: string
}

export interface CatalogCard {
  provider: string
  provider_card_id: string
  sport: Sport
  player_name: string
  year: number
  manufacturer: string
  set_name: string
  card_number: string
  team: string | null
  parallel: string | null
  rookie_card: boolean
  autograph: boolean
  memorabilia: boolean
  image_url: string | null
  available_price_estimates: PriceEstimateTier | null
  /** Present when a provider includes release identity. */
  provider_release_id?: string | null
  release_name?: string | null
  subset?: string | null
  year_label?: string | null
  card_number_available?: boolean
  match_source?: 'release' | 'catalog' | string | null
  /** Local CatalogCard.id when this result is an imported checklist row. */
  checklist_entry_id?: string | null
  checklist_group?: string | null
  subset_name?: string | null
}

export interface CatalogSearchResponse {
  query: string
  results: CatalogCard[]
  count: number
  provider?: string | null
  fallback_used?: boolean
  warning?: string | null
}

export interface ValuationResponse {
  estimated_value: string | null
  currency: string
  valuation_type: string
  source: string
  source_card_id: string
  condition: string | null
  grading_company: string | null
  grade: string | null
  retrieved_at: string
  confidence: string
  explanation: string
  cache_hit?: boolean
  message?: string | null
  sample_size?: number | null
}

export interface CardSightStatus {
  configured: boolean
  available: boolean
  provider: string
  local_monthly_budget: number
  local_calls_used: number
  local_calls_remaining: number
  period_start: string
  pricing_refresh_hours: number
  last_error: string | null
}

export interface ValuationRefreshResponse {
  card_id: string
  valuation: ValuationResponse
  applied_to_card: boolean
  manual_value_preserved: boolean
  cache_hit: boolean
}
