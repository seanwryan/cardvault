export interface GroupProgress {
  owned: number
  total: number
  missing: number
  percentage: number | null
}

export interface SubsetProgress {
  name: string
  owned: number
  total: number
  missing: number
  percentage: number | null
  checklist_group?: string | null
  sort_order?: number
}

export interface CollectionProgress {
  collection_id: string
  card_set_id: string
  checklist_imported: boolean
  checklist_card_count: number
  unique_owned_count: number
  total_owned_copies: number
  missing_count: number
  duplicate_copy_count: number
  unmatched_owned_count: number
  ambiguous_owned_count: number
  completion_percentage: number | null
  groups: Record<string, GroupProgress>
  full_release: GroupProgress
  subsets?: SubsetProgress[]
  variant_groups?: VariantGroupProgress[]
  collection_stats_only: boolean
}

export interface VariantProgressRow {
  id: string
  name: string
  display_name?: string
  variant_type: string
  is_standard: boolean
  serial_limit: number | null
  one_of_one: boolean
  owned: number
  total: number
  missing: number
  percentage: number | null
  active: boolean
}

export interface VariantGroupProgress {
  id: string
  name: string
  category: string
  category_label: string
  has_standard: boolean
  entry_total: number
  standard_owned: number
  active_variant_count: number
  variant_count: number
  variants: VariantProgressRow[]
}

export type ChecklistStatusFilter =
  | 'all'
  | 'owned'
  | 'missing'
  | 'duplicates'
  | 'unmatched'

export type ChecklistGroupFilter = 'all' | 'base' | 'insert' | 'parallel' | 'other'

export interface ChecklistItem {
  id: string | null
  card_number: string | null
  player_name: string | null
  team: string | null
  subset: string | null
  parallel: string | null
  group: string
  image_url: string | null
  owned: boolean
  owned_quantity: number
  owned_card_ids: string[]
  match_method: string | null
  ambiguous: boolean
  source_record_id: string | null
  rookie_card?: boolean
  autograph?: boolean
  memorabilia?: boolean
  is_numbered?: boolean
  serial_number_limit?: number | null
  print_run_text?: string | null
  insert_name?: string | null
  display_labels?: string[]
}

export interface ChecklistListResponse {
  items: ChecklistItem[]
  total: number
  page: number
  page_size: number
  collection_id: string
  card_set_id: string
  available_filters?: Record<string, boolean>
}

export interface ChecklistListParams {
  status?: ChecklistStatusFilter
  group?: ChecklistGroupFilter
  player?: string
  team?: string
  card_number?: string
  subset?: string
  flag?:
    | 'all'
    | 'base'
    | 'insert'
    | 'rookie'
    | 'autograph'
    | 'memorabilia'
    | 'parallel'
    | 'numbered'
  page?: number
  page_size?: number
  sort?: 'card_number' | 'player' | 'team' | 'subset'
}

export interface TrackedSetProgress {
  collection_id: string
  collection_name: string
  card_set_id: string
  display_name: string
  base_owned: number
  base_total: number
  base_percentage: number | null
  full_owned: number
  full_total: number
  full_percentage: number | null
  missing_count: number
  completion_percentage: number | null
}

export interface ProgressOverview {
  tracked_sets: TrackedSetProgress[]
  sets_in_progress: TrackedSetProgress[]
  most_complete_set: TrackedSetProgress | null
  total_missing_across_tracked: number
  recently_completed_cards: unknown[]
}
