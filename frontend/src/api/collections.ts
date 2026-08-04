import { apiRequest } from './client'
import type { Card, CardListParams } from '../types/card'
import type {
  CreateCollectionFromCardSetPayload,
  CreateCollectionFromManualSetPayload,
} from '../types/cardSet'
import type {
  Collection,
  CollectionCreate,
  CollectionTreeResponse,
  CollectionUpdate,
} from '../types/collection'
import type {
  ChecklistListParams,
  ChecklistListResponse,
  CollectionProgress,
  ProgressOverview,
} from '../types/collectionProgress'
import type {
  FastEntryCreateResponse,
  FastEntrySearchResponse,
  FastEntryUndoResponse,
} from '../types/fastEntry'

export interface ChecklistMatchCandidate {
  checklist_entry_id: string
  card_number: string
  player_name: string
  team?: string | null
  subset?: string | null
  subset_name?: string | null
  parallel?: string | null
  checklist_group?: string | null
  source_record_id?: string | null
}

export interface ChecklistMatchSuggestion {
  status: string
  reason?: string | null
  match: ChecklistMatchCandidate | null
  candidates: ChecklistMatchCandidate[]
  confidence?: string
  repaired?: boolean
  link?: {
    checklist_entry_id: string
    match_method?: string | null
    is_manual?: boolean
  }
}

function buildCardQuery(params: CardListParams = {}): string {
  const search = new URLSearchParams()
  if (params.sport) search.set('sport', params.sport)
  if (params.player_name) search.set('player_name', params.player_name)
  if (params.year !== undefined) search.set('year', String(params.year))
  if (params.team) search.set('team', params.team)
  if (params.manufacturer) search.set('manufacturer', params.manufacturer)
  if (params.rookie_card !== undefined) {
    search.set('rookie_card', String(params.rookie_card))
  }
  if (params.limit !== undefined) search.set('limit', String(params.limit))
  if (params.offset !== undefined) search.set('offset', String(params.offset))
  const query = search.toString()
  return query ? `?${query}` : ''
}

function buildChecklistQuery(params: ChecklistListParams = {}): string {
  const search = new URLSearchParams()
  if (params.status) search.set('status', params.status)
  if (params.group) search.set('group', params.group)
  if (params.player) search.set('player', params.player)
  if (params.team) search.set('team', params.team)
  if (params.card_number) search.set('card_number', params.card_number)
  if (params.subset) search.set('subset', params.subset)
  if (params.flag && params.flag !== 'all') search.set('flag', params.flag)
  if (params.page !== undefined) search.set('page', String(params.page))
  if (params.page_size !== undefined) {
    search.set('page_size', String(params.page_size))
  }
  if (params.sort) search.set('sort', params.sort)
  const query = search.toString()
  return query ? `?${query}` : ''
}

export async function listCollections(): Promise<Collection[]> {
  return apiRequest<Collection[]>('/api/collections')
}

export async function getCollectionTree(): Promise<CollectionTreeResponse> {
  return apiRequest<CollectionTreeResponse>('/api/collections/tree')
}

export async function getCollection(collectionId: string): Promise<Collection> {
  return apiRequest<Collection>(`/api/collections/${collectionId}`)
}

export async function getCollectionProgress(
  collectionId: string,
): Promise<CollectionProgress> {
  return apiRequest<CollectionProgress>(
    `/api/collections/${collectionId}/progress`,
  )
}

export async function listCollectionChecklist(
  collectionId: string,
  params: ChecklistListParams = {},
): Promise<ChecklistListResponse> {
  return apiRequest<ChecklistListResponse>(
    `/api/collections/${collectionId}/checklist${buildChecklistQuery(params)}`,
  )
}

export async function linkChecklistCard(
  collectionId: string,
  checklistCardId: string,
  ownedCardId: string,
): Promise<CollectionProgress> {
  return apiRequest<CollectionProgress>(
    `/api/collections/${collectionId}/checklist/${checklistCardId}/link`,
    {
      method: 'POST',
      body: JSON.stringify({ owned_card_id: ownedCardId }),
    },
  )
}

export async function suggestChecklistMatch(
  collectionId: string,
  params: {
    card_number: string
    subset?: string | null
    player_name?: string | null
  },
): Promise<ChecklistMatchSuggestion> {
  const search = new URLSearchParams()
  search.set('card_number', params.card_number)
  if (params.subset) search.set('subset', params.subset)
  if (params.player_name) search.set('player_name', params.player_name)
  return apiRequest<ChecklistMatchSuggestion>(
    `/api/collections/${collectionId}/checklist/suggest?${search.toString()}`,
  )
}

export async function unlinkChecklistCard(
  collectionId: string,
  checklistCardId: string,
  ownedCardId: string,
): Promise<CollectionProgress> {
  return apiRequest<CollectionProgress>(
    `/api/collections/${collectionId}/checklist/${checklistCardId}/link/${ownedCardId}`,
    { method: 'DELETE' },
  )
}

export async function searchFastEntry(
  collectionId: string,
  q: string,
  limit = 12,
): Promise<FastEntrySearchResponse> {
  const search = new URLSearchParams()
  if (q) search.set('q', q)
  search.set('limit', String(limit))
  return apiRequest<FastEntrySearchResponse>(
    `/api/collections/${collectionId}/fast-entry/search?${search.toString()}`,
  )
}

export async function createFastEntry(
  collectionId: string,
  payload: {
    checklist_entry_id: string
    duplicate_behavior?: 'increment_quantity' | 'separate_copy'
    parallel?: string | null
    checklist_variant_id?: string | null
    serial_number?: number | null
    serial_total?: number | null
  },
): Promise<FastEntryCreateResponse> {
  return apiRequest<FastEntryCreateResponse>(
    `/api/collections/${collectionId}/fast-entry`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  )
}

export async function undoFastEntry(
  collectionId: string,
  payload: { card_id: string; previous_quantity?: number },
): Promise<FastEntryUndoResponse> {
  return apiRequest<FastEntryUndoResponse>(
    `/api/collections/${collectionId}/fast-entry/undo`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  )
}

export async function getProgressOverview(): Promise<ProgressOverview> {
  return apiRequest<ProgressOverview>('/api/collections/progress-overview')
}

export async function createCollection(
  payload: CollectionCreate,
): Promise<Collection> {
  return apiRequest<Collection>('/api/collections', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function createCollectionFromCardSet(
  payload: CreateCollectionFromCardSetPayload,
): Promise<Collection> {
  return apiRequest<Collection>('/api/collections/from-card-set', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function createCollectionFromManualSet(
  payload: CreateCollectionFromManualSetPayload,
): Promise<Collection> {
  return apiRequest<Collection>('/api/collections/from-manual-set', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function updateCollection(
  collectionId: string,
  payload: CollectionUpdate,
): Promise<Collection> {
  return apiRequest<Collection>(`/api/collections/${collectionId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
}

export async function deleteCollection(collectionId: string): Promise<void> {
  return apiRequest<void>(`/api/collections/${collectionId}`, {
    method: 'DELETE',
  })
}

export async function listCollectionCards(
  collectionId: string,
  params: CardListParams = {},
): Promise<Card[]> {
  return apiRequest<Card[]>(
    `/api/collections/${collectionId}/cards${buildCardQuery(params)}`,
  )
}

export async function listAllCollectionCards(
  collectionId: string,
  params: Omit<CardListParams, 'limit' | 'offset' | 'collection_id' | 'unfiled'> = {},
): Promise<Card[]> {
  const pageSize = 100
  let offset = 0
  const all: Card[] = []

  while (true) {
    const page = await listCollectionCards(collectionId, {
      ...params,
      limit: pageSize,
      offset,
    })
    all.push(...page)
    if (page.length < pageSize) break
    offset += pageSize
  }

  return all
}
