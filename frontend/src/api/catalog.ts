import { apiRequest } from './client'
import type {
  CatalogCard,
  CatalogSearchResponse,
  CardSightStatus,
  ValuationRefreshResponse,
  ValuationResponse,
} from '../types/catalog'
import type {
  CatalogCsvSchema,
  CatalogImportSummary,
  CatalogSet,
  CatalogSetCard,
} from '../types/catalogImport'
import type { Sport } from '../types/card'

export async function searchCatalog(
  query: string,
  limit = 20,
  provider?: string,
): Promise<CatalogSearchResponse> {
  const params = new URLSearchParams({
    q: query,
    limit: String(limit),
  })
  if (provider) params.set('provider', provider)
  return apiRequest<CatalogSearchResponse>(`/api/catalog/search?${params}`)
}

export async function getCatalogCard(
  provider: string,
  providerCardId: string,
): Promise<CatalogCard> {
  return apiRequest<CatalogCard>(
    `/api/catalog/cards/${encodeURIComponent(provider)}/${encodeURIComponent(providerCardId)}`,
  )
}

export async function getCatalogValuation(
  provider: string,
  providerCardId: string,
  options: {
    condition?: string
    grading_company?: string
    grade?: string
  } = {},
): Promise<ValuationResponse> {
  const params = new URLSearchParams()
  if (options.condition) params.set('condition', options.condition)
  if (options.grading_company) params.set('grading_company', options.grading_company)
  if (options.grade) params.set('grade', options.grade)
  const query = params.toString()
  const suffix = query ? `?${query}` : ''
  return apiRequest<ValuationResponse>(
    `/api/catalog/cards/${encodeURIComponent(provider)}/${encodeURIComponent(providerCardId)}/valuation${suffix}`,
  )
}

export async function getCardSightStatus(): Promise<CardSightStatus> {
  return apiRequest<CardSightStatus>('/api/integrations/cardsight/status')
}

export async function refreshCardValuation(
  cardId: string,
): Promise<ValuationRefreshResponse> {
  return apiRequest<ValuationRefreshResponse>(
    `/api/cards/${encodeURIComponent(cardId)}/valuation/refresh`,
    { method: 'POST' },
  )
}

export async function getCatalogCsvSchema(): Promise<CatalogCsvSchema> {
  return apiRequest<CatalogCsvSchema>('/api/catalog/schema')
}

export async function listCatalogSets(filters: {
  sport?: Sport | ''
  season?: string
  manufacturer?: string
  product_name?: string
} = {}): Promise<CatalogSet[]> {
  const params = new URLSearchParams()
  if (filters.sport) params.set('sport', filters.sport)
  if (filters.season) params.set('season', filters.season)
  if (filters.manufacturer) params.set('manufacturer', filters.manufacturer)
  if (filters.product_name) params.set('product_name', filters.product_name)
  const query = params.toString()
  return apiRequest<CatalogSet[]>(`/api/catalog/sets${query ? `?${query}` : ''}`)
}

export async function getCatalogSet(setId: string): Promise<CatalogSet> {
  return apiRequest<CatalogSet>(`/api/catalog/sets/${setId}`)
}

export async function listCatalogSetCards(
  setId: string,
  options: { q?: string; limit?: number; offset?: number } = {},
): Promise<CatalogSetCard[]> {
  const params = new URLSearchParams()
  if (options.q) params.set('q', options.q)
  if (options.limit !== undefined) params.set('limit', String(options.limit))
  if (options.offset !== undefined) params.set('offset', String(options.offset))
  const query = params.toString()
  return apiRequest<CatalogSetCard[]>(
    `/api/catalog/sets/${setId}/cards${query ? `?${query}` : ''}`,
  )
}

export async function validateCatalogImport(
  file: File,
): Promise<CatalogImportSummary> {
  const body = new FormData()
  body.append('file', file)
  return apiRequest<CatalogImportSummary>('/api/catalog/imports/validate', {
    method: 'POST',
    body,
  })
}

export async function importCatalogCsv(file: File): Promise<CatalogImportSummary> {
  const body = new FormData()
  body.append('file', file)
  return apiRequest<CatalogImportSummary>('/api/catalog/imports?confirm=true', {
    method: 'POST',
    body,
  })
}
