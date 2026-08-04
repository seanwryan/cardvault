import { API_BASE_URL, ApiError, apiRequest, formatApiDetail } from './client'
import type {
  Card,
  CardCreate,
  CardListParams,
  CardSearchParams,
  CardSearchResponse,
  CardUpdate,
  ApiValidationError,
} from '../types/card'

function appendParam(
  search: URLSearchParams,
  key: string,
  value: string | number | boolean | undefined | null,
) {
  if (value === undefined || value === null || value === '') return
  search.set(key, String(value))
}

function buildListQuery(params: CardListParams = {}): string {
  const search = new URLSearchParams()

  appendParam(search, 'sport', params.sport)
  appendParam(search, 'player_name', params.player_name)
  appendParam(search, 'year', params.year)
  appendParam(search, 'team', params.team)
  appendParam(search, 'manufacturer', params.manufacturer)
  appendParam(search, 'rookie_card', params.rookie_card)
  appendParam(search, 'collection_id', params.collection_id)
  appendParam(search, 'unfiled', params.unfiled)
  appendParam(search, 'limit', params.limit)
  appendParam(search, 'offset', params.offset)

  const query = search.toString()
  return query ? `?${query}` : ''
}

function buildSearchQuery(params: CardSearchParams = {}): string {
  const search = new URLSearchParams()

  appendParam(search, 'q', params.q)
  appendParam(search, 'collection_id', params.collection_id)
  appendParam(search, 'unfiled', params.unfiled)
  appendParam(search, 'sport', params.sport)
  appendParam(search, 'year', params.year)
  appendParam(search, 'manufacturer', params.manufacturer)
  appendParam(search, 'set_name', params.set_name)
  appendParam(search, 'player_name', params.player_name)
  appendParam(search, 'team', params.team)
  appendParam(search, 'condition', params.condition)
  appendParam(search, 'storage_location', params.storage_location)
  appendParam(search, 'favorite', params.favorite)
  appendParam(search, 'for_trade', params.for_trade)
  appendParam(search, 'for_sale', params.for_sale)
  appendParam(search, 'wishlist', params.wishlist)
  appendParam(search, 'graded', params.graded)
  appendParam(search, 'rookie_card', params.rookie_card)
  appendParam(search, 'sort', params.sort)
  appendParam(search, 'order', params.order)
  appendParam(search, 'limit', params.limit)
  appendParam(search, 'offset', params.offset)

  const query = search.toString()
  return query ? `?${query}` : ''
}

export async function listCards(params: CardListParams = {}): Promise<Card[]> {
  return apiRequest<Card[]>(`/api/cards${buildListQuery(params)}`)
}

export async function listAllCards(
  params: Omit<CardListParams, 'limit' | 'offset'> = {},
): Promise<Card[]> {
  const pageSize = 100
  let offset = 0
  const all: Card[] = []

  while (true) {
    const page = await listCards({ ...params, limit: pageSize, offset })
    all.push(...page)
    if (page.length < pageSize) {
      break
    }
    offset += pageSize
  }

  return all
}

export async function searchCards(
  params: CardSearchParams = {},
): Promise<CardSearchResponse> {
  return apiRequest<CardSearchResponse>(`/api/cards/search${buildSearchQuery(params)}`)
}

export async function exportCardsCsv(params: CardSearchParams = {}): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/cards/export.csv${buildSearchQuery(params)}`,
  )

  if (!response.ok) {
    let detail: ApiValidationError['detail'] = response.statusText || 'Export failed'
    try {
      const data = (await response.json()) as ApiValidationError
      detail = data.detail ?? detail
    } catch {
      // keep status text
    }
    throw new ApiError(response.status, detail, formatApiDetail(detail))
  }

  const blob = await response.blob()
  const disposition = response.headers.get('Content-Disposition')
  const match = disposition?.match(/filename="?([^";]+)"?/i)
  const filename = match?.[1] ?? `cardvault-export-${new Date().toISOString().slice(0, 10)}.csv`

  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}

export async function getCard(cardId: string): Promise<Card> {
  return apiRequest<Card>(`/api/cards/${cardId}`)
}

export async function getCardChecklistMatch(cardId: string): Promise<{
  status: string
  reason?: string | null
  match: {
    checklist_entry_id: string
    card_number: string
    player_name: string
    team?: string | null
    subset?: string | null
    checklist_group?: string | null
  } | null
  candidates: Array<{
    checklist_entry_id: string
    card_number: string
    player_name: string
    subset?: string | null
  }>
  confidence?: string
  repaired?: boolean
}> {
  return apiRequest(`/api/cards/${cardId}/checklist-match`)
}

export async function repairCardChecklistMatch(
  cardId: string,
  options: { checklistEntryId?: string; auto?: boolean } = {},
): Promise<{
  status: string
  match: { checklist_entry_id: string; subset?: string | null } | null
  candidates: Array<{ checklist_entry_id: string; subset?: string | null }>
  repaired?: boolean
}> {
  const search = new URLSearchParams()
  if (options.checklistEntryId) search.set('checklist_entry_id', options.checklistEntryId)
  if (options.auto) search.set('auto', 'true')
  const query = search.toString()
  return apiRequest(`/api/cards/${cardId}/checklist-match${query ? `?${query}` : ''}`, {
    method: 'POST',
  })
}

export async function createCard(payload: CardCreate): Promise<Card> {
  return apiRequest<Card>('/api/cards', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function updateCard(
  cardId: string,
  payload: CardUpdate,
): Promise<Card> {
  return apiRequest<Card>(`/api/cards/${cardId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
}

export async function deleteCard(cardId: string): Promise<void> {
  return apiRequest<void>(`/api/cards/${cardId}`, {
    method: 'DELETE',
  })
}
