export type CollectionType = 'manual' | 'set'

export interface CardSetSummary {
  id: string
  provider: string
  provider_set_id: string | null
  provider_release_id: string | null
  display_name: string
  year: string | null
  sport: string | null
  league: string | null
  manufacturer: string | null
  brand: string | null
  set_name: string | null
  release_name: string | null
  expected_card_count: number | null
  image_url: string | null
  catalog_set_id?: string | null
  checklist_card_count?: number | null
  checklist_imported_at?: string | null
  checklist_last_refreshed_at?: string | null
  checklist_source_type?: string | null
  checklist_source_file_name?: string | null
  checklist_source_file_format?: string | null
  checklist_source_label?: string | null
  checklist_skipped_row_count?: number | null
}

export interface Collection {
  id: string
  name: string
  description: string | null
  parent_id: string | null
  card_set_id: string | null
  collection_type: CollectionType | string
  card_set?: CardSetSummary | null
  direct_card_count: number
  child_count: number
  created_at: string
  updated_at: string
}

export interface CollectionTreeNode extends Collection {
  children: CollectionTreeNode[]
}

export interface CollectionTreeResponse {
  collections: CollectionTreeNode[]
}

export interface CollectionCreate {
  name: string
  description?: string | null
  parent_id?: string | null
}

export interface CollectionUpdate {
  name?: string
  description?: string | null
  parent_id?: string | null
}
