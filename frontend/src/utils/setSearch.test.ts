import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { renderHook, act } from '@testing-library/react'
import { ApiError } from '../api/client'
import { useDebouncedValue } from '../utils/debounce'
import type { CardSetSearchItem } from '../types/cardSet'
import {
  EXTERNAL_SEARCH_DEBOUNCE_MS,
  EXTERNAL_SEARCH_MIN_CHARS,
  beginExternalRequest,
  classifyExternalSearchFailure,
  createExternalSearchSession,
  getCachedExternalSearch,
  mergeSetSearchResults,
  messageForExternalStatus,
  normalizeSetSearchQuery,
  rememberExternalSearch,
  setSearchIdentityKey,
  shouldRunExternalSearch,
} from '../utils/setSearch'

function makeItem(
  overrides: Partial<CardSetSearchItem> & Pick<CardSetSearchItem, 'display_name'>,
): CardSetSearchItem {
  return {
    id: null,
    provider: 'cardsight',
    provider_set_id: null,
    provider_release_id: null,
    canonical_name: overrides.display_name,
    year: null,
    sport: null,
    league: null,
    manufacturer: null,
    brand: null,
    set_name: null,
    release_name: null,
    expected_card_count: null,
    image_url: null,
    is_local: false,
    result_kind: 'release',
    ...overrides,
  }
}

describe('normalizeSetSearchQuery', () => {
  it('trims, collapses whitespace, and lowercases', () => {
    expect(normalizeSetSearchQuery('  NBA   Hoops ')).toBe('nba hoops')
  })
})

describe('debounce timing for set search', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it(`waits ${EXTERNAL_SEARCH_DEBOUNCE_MS}ms before updating the debounced value`, () => {
    const { result, rerender } = renderHook(
      ({ value }) => useDebouncedValue(value, EXTERNAL_SEARCH_DEBOUNCE_MS),
      { initialProps: { value: 'nb' } },
    )

    expect(result.current).toBe('nb')

    rerender({ value: 'nba' })
    act(() => {
      vi.advanceTimersByTime(EXTERNAL_SEARCH_DEBOUNCE_MS - 1)
    })
    expect(result.current).toBe('nb')

    act(() => {
      vi.advanceTimersByTime(1)
    })
    expect(result.current).toBe('nba')
  })

  it('resets the timer when the query keeps changing', () => {
    const { result, rerender } = renderHook(
      ({ value }) => useDebouncedValue(value, EXTERNAL_SEARCH_DEBOUNCE_MS),
      { initialProps: { value: 'n' } },
    )

    rerender({ value: 'nb' })
    act(() => {
      vi.advanceTimersByTime(400)
    })
    rerender({ value: 'nba' })
    act(() => {
      vi.advanceTimersByTime(400)
    })
    expect(result.current).toBe('n')

    act(() => {
      vi.advanceTimersByTime(EXTERNAL_SEARCH_DEBOUNCE_MS)
    })
    expect(result.current).toBe('nba')
  })
})

describe('minimum query length for external search', () => {
  it('requires at least 3 normalized characters', () => {
    const searched = new Set<string>()
    expect(shouldRunExternalSearch('nb', searched)).toBe(false)
    expect(shouldRunExternalSearch('nba', searched)).toBe(true)
    expect(EXTERNAL_SEARCH_MIN_CHARS).toBe(3)
  })

  it('does not search empty queries (dialog open)', () => {
    expect(shouldRunExternalSearch('', new Set())).toBe(false)
    expect(normalizeSetSearchQuery('   ')).toBe('')
  })
})

describe('dialog-session external search cache', () => {
  it('skips repeat external searches for the same normalized query', () => {
    const session = createExternalSearchSession()
    const q = normalizeSetSearchQuery('NBA Hoops')
    const items = [makeItem({ display_name: 'NBA Hoops', provider_release_id: 'r1' })]

    expect(shouldRunExternalSearch(q, session.searchedQueries)).toBe(true)
    rememberExternalSearch(session, q, items, 'ok')

    expect(shouldRunExternalSearch(q, session.searchedQueries)).toBe(false)
    expect(shouldRunExternalSearch(normalizeSetSearchQuery('nba   hoops'), session.searchedQueries)).toBe(
      false,
    )

    const cached = getCachedExternalSearch(session, q)
    expect(cached?.items).toEqual(items)
    expect(cached?.status).toBe('ok')
  })
})

describe('stale request handling', () => {
  it('ignores responses from superseded requests', () => {
    const session = createExternalSearchSession()
    const first = beginExternalRequest(session)
    const second = beginExternalRequest(session)

    expect(first.isCurrent()).toBe(false)
    expect(second.isCurrent()).toBe(true)

    // Late first response must not write session cache.
    if (first.isCurrent()) {
      rememberExternalSearch(session, 'nba', [makeItem({ display_name: 'stale' })], 'ok')
    }
    expect(session.searchedQueries.has('nba')).toBe(false)

    if (second.isCurrent()) {
      rememberExternalSearch(session, 'nba', [makeItem({ display_name: 'current' })], 'ok')
    }
    expect(getCachedExternalSearch(session, 'nba')?.items[0]?.display_name).toBe(
      'current',
    )
  })
})

describe('result deduplication', () => {
  it('prefers local results when provider identity matches', () => {
    const local = makeItem({
      display_name: 'NBA Hoops (saved)',
      provider: 'cardsight',
      provider_release_id: 'rel-1',
      is_local: true,
      id: 'local-1',
    })
    const external = makeItem({
      display_name: 'NBA Hoops',
      provider: 'cardsight',
      provider_release_id: 'rel-1',
      is_local: false,
    })
    const other = makeItem({
      display_name: 'Other',
      provider: 'cardsight',
      provider_release_id: 'rel-2',
    })

    const merged = mergeSetSearchResults([local], [external, other])
    expect(merged).toHaveLength(2)
    expect(merged[0]).toBe(local)
    expect(merged[1]).toBe(other)
    expect(setSearchIdentityKey(local)).toBe(setSearchIdentityKey(external))
  })
})

describe('external failure messaging', () => {
  it('maps budget errors to the API limit message', () => {
    const err = new ApiError(
      429,
      { code: 'cardsight_monthly_budget_reached', message: 'Budget reached' },
    )
    expect(classifyExternalSearchFailure(err)).toBe('limit')
    expect(messageForExternalStatus('limit')).toBe(
      'API limit reached; define the set manually',
    )
  })

  it('maps other failures to temporarily unavailable', () => {
    const err = new ApiError(
      503,
      { code: 'cardsight_unavailable', message: 'Down' },
    )
    expect(classifyExternalSearchFailure(err)).toBe('unavailable')
    expect(messageForExternalStatus('unavailable')).toBe(
      'Search temporarily unavailable',
    )
  })
})
