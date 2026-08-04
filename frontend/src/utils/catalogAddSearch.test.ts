import { describe, expect, it } from 'vitest'
import type { CatalogCard } from '../types/catalog'
import {
  ADD_CARD_ACTION_LABEL,
  buildCatalogSearchQuery,
  displayCardNumber,
  displayManufacturer,
  displayYear,
  formatCatalogResultMeta,
  mergeCatalogSearchResults,
  partitionRankedResults,
  rankCatalogResults,
  releaseSearchEligible,
  setContextLabel,
  type SetBackedAddContext,
} from './catalogAddSearch'

function makeCard(overrides: Partial<CatalogCard> = {}): CatalogCard {
  return {
    provider: 'cardsight',
    provider_card_id: 'c1',
    sport: 'basketball',
    player_name: 'Mitchell Robinson',
    year: 2025,
    manufacturer: 'Topps',
    set_name: 'NBA Hoops',
    card_number: '148',
    team: 'New York Knicks',
    parallel: null,
    rookie_card: false,
    autograph: false,
    memorabilia: false,
    image_url: null,
    available_price_estimates: null,
    ...overrides,
  }
}

const hoopsContext: SetBackedAddContext = {
  collectionId: 'col-1',
  collectionName: 'Hoops binder',
  cardSetId: 'set-1',
  setDisplayName: 'NBA Hoops',
  year: '2025-26',
  manufacturer: 'Topps',
  brand: null,
  setName: 'NBA Hoops',
  releaseName: 'NBA Hoops',
  sport: 'basketball',
  providerReleaseId: 'rel-hoops',
  providerSetId: null,
}

describe('current-set ranking', () => {
  it('ranks exact release, year+set, player+number, then broader', () => {
    const releaseMatch = makeCard({
      provider_card_id: 'r',
      player_name: 'Release Match',
      provider_release_id: 'rel-hoops',
      card_number: '1',
    })
    const yearSet = makeCard({
      provider_card_id: 'y',
      player_name: 'Year Set',
      card_number: '2',
    })
    const playerNumber = makeCard({
      provider_card_id: 'p',
      player_name: 'Jalen Brunson',
      year: 2024,
      set_name: 'Prizm',
      card_number: '10',
    })
    const broader = makeCard({
      provider_card_id: 'b',
      player_name: 'Someone Else',
      year: 2019,
      set_name: 'Chrome',
      card_number: '99',
    })

    const ranked = rankCatalogResults(
      [broader, playerNumber, yearSet, releaseMatch],
      hoopsContext,
      { playerName: 'Jalen Brunson', cardNumber: '10' },
    )

    expect(ranked.map((item) => item.card.provider_card_id)).toEqual([
      'r',
      'y',
      'p',
      'b',
    ])
    expect(ranked[0]?.tier).toBe('release')
    expect(ranked[1]?.tier).toBe('year_set')
    expect(ranked[1]?.matchesCurrentSet).toBe(true)
    expect(ranked[2]?.tier).toBe('player_number')
    expect(ranked[3]?.tier).toBe('broader')
    expect(ranked[3]?.matchesCurrentSet).toBe(false)
  })

  it('partitions current-set vs other results', () => {
    const ranked = rankCatalogResults(
      [
        makeCard({ provider_card_id: 'in', set_name: 'NBA Hoops', year: 2025 }),
        makeCard({
          provider_card_id: 'out',
          set_name: 'Prizm',
          year: 2024,
          player_name: 'Other',
        }),
      ],
      hoopsContext,
    )
    const parts = partitionRankedResults(ranked)
    expect(parts.currentSet.map((item) => item.card.provider_card_id)).toEqual([
      'in',
    ])
    expect(parts.other.map((item) => item.card.provider_card_id)).toEqual([
      'out',
    ])
  })
})

describe('hidden placeholder values', () => {
  it('hides 0 years, em-dash numbers, and Unknown manufacturer', () => {
    expect(displayYear(0)).toBeNull()
    expect(displayYear(2025)).toBe('2025')
    expect(displayCardNumber('—')).toBeNull()
    expect(displayCardNumber('0')).toBeNull()
    expect(displayCardNumber('148')).toBe('148')
    expect(displayManufacturer('Unknown')).toBeNull()
    expect(displayManufacturer('')).toBeNull()
    expect(displayManufacturer('Topps')).toBe('Topps')

    expect(
      formatCatalogResultMeta(
        makeCard({
          year: 0,
          manufacturer: 'Unknown',
          set_name: 'Unknown',
          card_number: '—',
        }),
      ),
    ).toBe('')
  })
})

describe('exact card-number preference', () => {
  it('prioritizes exact card numbers within the current set', () => {
    const wrongNumber = makeCard({
      provider_card_id: 'wrong',
      card_number: '12',
      player_name: 'A',
    })
    const exactNumber = makeCard({
      provider_card_id: 'exact',
      card_number: '148',
      player_name: 'B',
    })
    const otherSetExact = makeCard({
      provider_card_id: 'other',
      set_name: 'Prizm',
      year: 2024,
      card_number: '148',
      player_name: 'C',
    })

    const ranked = rankCatalogResults(
      [wrongNumber, otherSetExact, exactNumber],
      hoopsContext,
      { playerName: '', cardNumber: '148' },
    )

    expect(ranked[0]?.card.provider_card_id).toBe('exact')
    expect(ranked[0]?.exactCardNumber).toBe(true)
    expect(ranked[0]?.matchesCurrentSet).toBe(true)
  })
})

describe('obvious add action', () => {
  it('exposes a clear Add this card primary action on ranked results', () => {
    const ranked = rankCatalogResults([makeCard()], hoopsContext)
    expect(ADD_CARD_ACTION_LABEL).toBe('Add this card')
    expect(ranked[0]?.primaryActionLabel).toBe('Add this card')
  })
})

describe('set-aware query building', () => {
  it('does not search until the user types something', () => {
    expect(
      buildCatalogSearchQuery(
        { freeText: '', playerName: '', cardNumber: '' },
        hoopsContext,
      ),
    ).toBeNull()
  })

  it('appends set context when the user provides a query', () => {
    const q = buildCatalogSearchQuery(
      { freeText: 'Robinson', playerName: '', cardNumber: '148' },
      hoopsContext,
    )
    expect(q).toContain('Robinson')
    expect(q).toContain('148')
    expect(q).toContain('2025-26')
    expect(q).toContain('NBA Hoops')
  })

  it('builds the empty-set banner label', () => {
    expect(setContextLabel(hoopsContext)).toBe('NBA Hoops 2025-26')
  })
})

describe('release-specific results', () => {
  it('ranks release match_source ahead of broad catalog hits', () => {
    const releaseHit = makeCard({
      provider_card_id: 'rel-card',
      match_source: 'release',
      card_number: '148',
      set_name: 'Base Set',
    })
    const broadHit = makeCard({
      provider_card_id: 'broad',
      set_name: 'NBA Hoops',
      year: 2025,
      card_number: '99',
    })
    const ranked = rankCatalogResults([broadHit, releaseHit], hoopsContext)
    expect(ranked[0]?.card.provider_card_id).toBe('rel-card')
    expect(ranked[0]?.matchesCurrentSet).toBe(true)
    expect(ranked[0]?.tier).toBe('release')
  })

  it('merges release results before broad results without duplicates', () => {
    const shared = makeCard({ provider_card_id: 'same', match_source: 'release' })
    const broadDup = makeCard({ provider_card_id: 'same' })
    const broadOnly = makeCard({ provider_card_id: 'broad-only', player_name: 'Other' })
    const merged = mergeCatalogSearchResults([shared], [broadDup, broadOnly])
    expect(merged.map((card) => card.provider_card_id)).toEqual(['same', 'broad-only'])
    expect(merged[0]?.match_source).toBe('release')
  })

  it('requires player (>=2) or card number for release search eligibility', () => {
    expect(releaseSearchEligible({ freeText: '', playerName: 'M', cardNumber: '' })).toBe(
      false,
    )
    expect(
      releaseSearchEligible({ freeText: '', playerName: 'Mi', cardNumber: '' }),
    ).toBe(true)
    expect(
      releaseSearchEligible({ freeText: '', playerName: '', cardNumber: '1' }),
    ).toBe(true)
  })
})
