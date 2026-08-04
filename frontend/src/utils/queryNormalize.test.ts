import { describe, expect, it } from 'vitest'
import {
  catalogSubmitCacheKey,
  normalizeCardNumber,
  normalizeSearchQuery,
} from './queryNormalize'
import {
  createExternalSearchSession,
  rememberExternalSearch,
  shouldRunExternalSearch,
  normalizeSetSearchQuery,
} from './setSearch'

describe('query normalization', () => {
  it('treats equivalent player queries as one cache key', () => {
    expect(normalizeSearchQuery('Patrick Williams')).toBe(
      normalizeSearchQuery('  patrick   williams  '),
    )
    expect(normalizeSearchQuery('Patrick Williams')).toBe(
      normalizeSetSearchQuery('Patrick Williams'),
    )
  })

  it('normalizes card numbers consistently', () => {
    expect(normalizeCardNumber('#148')).toBe('148')
    expect(normalizeCardNumber(' 148 ')).toBe('148')
  })

  it('builds stable submit keys for player + number', () => {
    const a = catalogSubmitCacheKey({
      playerName: 'Patrick Williams',
      cardNumber: '#12',
      releaseId: 'rel-1',
    })
    const b = catalogSubmitCacheKey({
      freeText: '  patrick   williams ',
      cardNumber: '12',
      releaseId: 'rel-1',
    })
    expect(a).toBe(b)
  })
})

describe('external search submission dedupe', () => {
  it('does not re-run an already submitted normalized query', () => {
    const session = createExternalSearchSession()
    const q = normalizeSetSearchQuery('  Patrick   Williams ')
    rememberExternalSearch(session, q, [], 'ok')
    expect(shouldRunExternalSearch(q, session.searchedQueries)).toBe(false)
    expect(
      shouldRunExternalSearch(
        normalizeSetSearchQuery('patrick williams'),
        session.searchedQueries,
      ),
    ).toBe(false)
  })
})
