import { ApiError } from '../api/client'
import type { CardSetSearchItem } from '../types/cardSet'

export const LOCAL_SEARCH_DEBOUNCE_MS = 300
export const EXTERNAL_SEARCH_DEBOUNCE_MS = 800
export const LOCAL_SEARCH_MIN_CHARS = 2
export const EXTERNAL_SEARCH_MIN_CHARS = 3

export type ExternalSearchUxStatus = 'ok' | 'unavailable' | 'limit'

/** Normalize a query for session cache / identity comparison. */
export function normalizeSetSearchQuery(query: string): string {
  return query
    .trim()
    .toLowerCase()
    .replace(/[#]+/g, ' ')
    .replace(/[^\w\s\-./]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

/** Provider identity key used to dedupe local vs external hits. */
export function setSearchIdentityKey(item: CardSetSearchItem): string {
  const provider = (item.provider || '').toLowerCase()
  if (item.provider_release_id) {
    return `release:${provider}:${item.provider_release_id}`.toLowerCase()
  }
  if (item.provider_set_id) {
    return `set:${provider}:${item.provider_set_id}`.toLowerCase()
  }
  if (item.id) {
    return `id:${item.id}`
  }
  return `name:${provider}:${item.display_name}`.toLowerCase()
}

/** Merge lists, preferring local items when provider identity matches. */
export function mergeSetSearchResults(
  local: CardSetSearchItem[],
  external: CardSetSearchItem[],
): CardSetSearchItem[] {
  const seen = new Set<string>()
  const out: CardSetSearchItem[] = []

  for (const item of local) {
    const key = setSearchIdentityKey(item)
    if (seen.has(key)) continue
    seen.add(key)
    out.push(item)
  }

  for (const item of external) {
    const key = setSearchIdentityKey(item)
    if (seen.has(key)) continue
    seen.add(key)
    out.push(item)
  }

  return out
}

export function shouldRunExternalSearch(
  normalizedQuery: string,
  searchedQueries: ReadonlySet<string>,
): boolean {
  return (
    normalizedQuery.length >= EXTERNAL_SEARCH_MIN_CHARS &&
    !searchedQueries.has(normalizedQuery)
  )
}

export function classifyExternalSearchFailure(
  err: unknown,
): Exclude<ExternalSearchUxStatus, 'ok'> {
  if (err instanceof ApiError) {
    const code = extractErrorCode(err)
    if (
      code === 'cardsight_monthly_budget_reached' ||
      code === 'cardsight_rate_limited' ||
      err.status === 429
    ) {
      return 'limit'
    }
  }
  return 'unavailable'
}

export function classifyExternalWarning(
  warning: string | null | undefined,
): Exclude<ExternalSearchUxStatus, 'ok'> | null {
  if (!warning) return null
  if (
    warning === 'cardsight_monthly_budget_reached' ||
    warning === 'cardsight_rate_limited'
  ) {
    return 'limit'
  }
  return 'unavailable'
}

export function messageForExternalStatus(
  status: Exclude<ExternalSearchUxStatus, 'ok'>,
): string {
  if (status === 'limit') {
    return 'API limit reached; define the set manually'
  }
  return 'Search temporarily unavailable'
}

function extractErrorCode(err: ApiError): string | null {
  const detail = err.detail
  if (detail && typeof detail === 'object' && !Array.isArray(detail)) {
    const code = (detail as { code?: unknown }).code
    if (typeof code === 'string' && code.trim()) return code
  }
  return null
}

export interface ExternalSearchSession {
  searchedQueries: Set<string>
  resultCache: Map<string, CardSetSearchItem[]>
  statusCache: Map<string, ExternalSearchUxStatus>
  /** Monotonic id so late responses can be ignored. */
  requestSerial: number
}

export function createExternalSearchSession(): ExternalSearchSession {
  return {
    searchedQueries: new Set(),
    resultCache: new Map(),
    statusCache: new Map(),
    requestSerial: 0,
  }
}

export function beginExternalRequest(
  session: ExternalSearchSession,
): { requestId: number; isCurrent: () => boolean } {
  const requestId = ++session.requestSerial
  return {
    requestId,
    isCurrent: () => session.requestSerial === requestId,
  }
}

export function rememberExternalSearch(
  session: ExternalSearchSession,
  normalizedQuery: string,
  items: CardSetSearchItem[],
  status: ExternalSearchUxStatus,
): void {
  session.searchedQueries.add(normalizedQuery)
  session.resultCache.set(normalizedQuery, items)
  session.statusCache.set(normalizedQuery, status)
}

export function getCachedExternalSearch(
  session: ExternalSearchSession,
  normalizedQuery: string,
): { items: CardSetSearchItem[]; status: ExternalSearchUxStatus } | null {
  if (!session.searchedQueries.has(normalizedQuery)) return null
  return {
    items: session.resultCache.get(normalizedQuery) ?? [],
    status: session.statusCache.get(normalizedQuery) ?? 'ok',
  }
}
