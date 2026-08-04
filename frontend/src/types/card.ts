export type Sport = 'baseball' | 'basketball'

export type CardCondition =
  | 'mint'
  | 'near_mint'
  | 'excellent'
  | 'very_good'
  | 'good'
  | 'fair'
  | 'poor'
  | 'unknown'

export const CARD_CONDITIONS: CardCondition[] = [
  'mint',
  'near_mint',
  'excellent',
  'very_good',
  'good',
  'fair',
  'poor',
  'unknown',
]

export const CARD_CONDITION_LABELS: Record<CardCondition, string> = {
  mint: 'Mint',
  near_mint: 'Near Mint',
  excellent: 'Excellent',
  very_good: 'Very Good',
  good: 'Good',
  fair: 'Fair',
  poor: 'Poor',
  unknown: 'Unknown',
}

export type CardSort =
  | 'recently_added'
  | 'oldest_added'
  | 'player_name'
  | 'set_name'
  | 'card_number'
  | 'purchase_price'
  | 'estimated_value'

export const CARD_SORT_OPTIONS: Array<{ value: CardSort; label: string }> = [
  { value: 'recently_added', label: 'Recently added' },
  { value: 'oldest_added', label: 'Oldest added' },
  { value: 'player_name', label: 'Player name' },
  { value: 'set_name', label: 'Set name' },
  { value: 'card_number', label: 'Card number' },
  { value: 'purchase_price', label: 'Purchase price' },
  { value: 'estimated_value', label: 'Estimated value' },
]

export interface Card {
  id: string
  sport: Sport
  player_name: string
  year: number
  manufacturer: string
  set_name: string
  card_number: string
  team: string | null
  parallel: string | null
  subset: string | null
  quantity: number
  rookie_card: boolean
  autograph: boolean
  memorabilia: boolean
  serial_number: number | null
  serial_total: number | null
  condition: string | null
  grading_company: string | null
  grade: string | null
  purchase_price: string | null
  purchase_date: string | null
  estimated_value: string | null
  storage_location: string | null
  notes: string | null
  favorite: boolean
  for_trade: boolean
  for_sale: boolean
  wishlist: boolean
  image_url: string | null
  local_image_path: string | null
  local_image_thumb_path: string | null
  local_image_url?: string | null
  local_image_thumb_url?: string | null
  collection_id: string | null
  catalog_provider: string | null
  catalog_card_id: string | null
  valuation_source: string | null
  valuation_updated_at: string | null
  valuation_confidence: string | null
  valuation_is_manual: boolean
  created_at: string
  updated_at: string
}

export interface CardCreate {
  sport: Sport
  player_name: string
  year: number
  manufacturer: string
  set_name: string
  card_number: string
  team?: string | null
  parallel?: string | null
  subset?: string | null
  quantity?: number
  rookie_card?: boolean
  autograph?: boolean
  memorabilia?: boolean
  serial_number?: number | null
  serial_total?: number | null
  condition?: string | null
  grading_company?: string | null
  grade?: string | null
  purchase_price?: string | number | null
  purchase_date?: string | null
  estimated_value?: string | number | null
  storage_location?: string | null
  notes?: string | null
  favorite?: boolean
  for_trade?: boolean
  for_sale?: boolean
  wishlist?: boolean
  image_url?: string | null
  local_image_path?: string | null
  local_image_thumb_path?: string | null
  collection_id?: string | null
  catalog_provider?: string | null
  catalog_card_id?: string | null
  checklist_entry_id?: string | null
  valuation_source?: string | null
  valuation_updated_at?: string | null
  valuation_confidence?: string | null
  valuation_is_manual?: boolean
}

export interface CardUpdate {
  sport?: Sport
  player_name?: string
  year?: number
  manufacturer?: string
  set_name?: string
  card_number?: string
  team?: string | null
  parallel?: string | null
  subset?: string | null
  quantity?: number
  rookie_card?: boolean
  autograph?: boolean
  memorabilia?: boolean
  serial_number?: number | null
  serial_total?: number | null
  condition?: string | null
  grading_company?: string | null
  grade?: string | null
  purchase_price?: string | number | null
  purchase_date?: string | null
  estimated_value?: string | number | null
  storage_location?: string | null
  notes?: string | null
  favorite?: boolean
  for_trade?: boolean
  for_sale?: boolean
  wishlist?: boolean
  image_url?: string | null
  local_image_path?: string | null
  local_image_thumb_path?: string | null
  collection_id?: string | null
  catalog_provider?: string | null
  catalog_card_id?: string | null
  valuation_source?: string | null
  valuation_updated_at?: string | null
  valuation_confidence?: string | null
  valuation_is_manual?: boolean
}

export interface CardListParams {
  sport?: Sport
  player_name?: string
  year?: number
  team?: string
  manufacturer?: string
  rookie_card?: boolean
  collection_id?: string
  unfiled?: boolean
  q?: string
  condition?: string
  storage_location?: string
  favorite?: boolean
  for_trade?: boolean
  for_sale?: boolean
  wishlist?: boolean
  graded?: boolean
  set_name?: string
  sort?: string
  order?: 'asc' | 'desc'
  limit?: number
  offset?: number
}

export interface CardSearchParams {
  q?: string
  collection_id?: string
  unfiled?: boolean
  sport?: Sport
  year?: number
  manufacturer?: string
  set_name?: string
  player_name?: string
  team?: string
  condition?: string
  storage_location?: string
  favorite?: boolean
  for_trade?: boolean
  for_sale?: boolean
  wishlist?: boolean
  graded?: boolean
  rookie_card?: boolean
  sort?: string
  order?: 'asc' | 'desc'
  limit?: number
  offset?: number
}

export interface CardSearchResponse {
  items: Card[]
  total: number
  limit: number
  offset: number
}

export interface ApiValidationError {
  detail:
    | string
    | Array<{
        loc: Array<string | number>
        msg: string
        type: string
      }>
    | {
        code?: string
        message?: string
      }
}
