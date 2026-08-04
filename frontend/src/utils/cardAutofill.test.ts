import { describe, expect, it } from 'vitest'
import type { CatalogCard } from '../types/catalog'
import type { SetBackedAddContext } from './catalogAddSearch'
import {
  applyCatalogAutofill,
  catalogResultHasImage,
  isVagueText,
  mapSetAndSubset,
  parseYearForSubmit,
  preferLinkedYear,
  prefillFromLinkedSet,
  type AutofillFormSlice,
} from './cardAutofill'

const context: SetBackedAddContext = {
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
  providerReleaseId: 'rel-1',
  providerSetId: null,
}

function blankForm(overrides: Partial<AutofillFormSlice> = {}): AutofillFormSlice {
  return {
    sport: 'baseball',
    player_name: '',
    year: '',
    manufacturer: '',
    set_name: '',
    subset: '',
    card_number: '',
    team: '',
    parallel: '',
    image_url: '',
    collection_id: '',
    rookie_card: false,
    autograph: false,
    memorabilia: false,
    catalog_provider: '',
    catalog_card_id: '',
    checklist_entry_id: '',
    ...overrides,
  }
}

function makeCard(overrides: Partial<CatalogCard> = {}): CatalogCard {
  return {
    provider: 'cardsight',
    provider_card_id: 'c1',
    sport: 'basketball',
    player_name: 'Mitchell Robinson',
    year: 2025,
    manufacturer: 'Unknown',
    set_name: 'Base Set',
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

describe('linked set fallback', () => {
  it('prefills identity from the linked CardSet before selection', () => {
    const next = prefillFromLinkedSet(blankForm(), context, new Set())
    expect(next.sport).toBe('basketball')
    expect(next.year).toBe('2025-26')
    expect(next.manufacturer).toBe('Topps')
    expect(next.set_name).toBe('NBA Hoops')
    expect(next.collection_id).toBe('col-1')
  })
})

describe('vague provider value rejection', () => {
  it('rejects Base Set / Unknown as main set or manufacturer', () => {
    expect(isVagueText('Base Set')).toBe(true)
    expect(isVagueText('Unknown')).toBe(true)
    expect(mapSetAndSubset('Base Set', context)).toEqual({
      set_name: 'NBA Hoops',
      subset: '',
    })

    const next = applyCatalogAutofill(
      blankForm({ year: '2025-26', manufacturer: 'Topps', set_name: 'NBA Hoops' }),
      makeCard(),
      context,
      new Set(),
    )
    expect(next.set_name).toBe('NBA Hoops')
    expect(next.subset).toBe('')
    expect(next.manufacturer).toBe('Topps')
  })

  it('stores a specific provider set name as subset when linked release exists', () => {
    expect(mapSetAndSubset('Hoops Premium', context)).toEqual({
      set_name: 'NBA Hoops',
      subset: 'Hoops Premium',
    })
  })
})

describe('year range preservation', () => {
  it('keeps linked 2025-26 over provider year 2025', () => {
    expect(preferLinkedYear(2025, '2025-26')).toBe('2025-26')
    const next = applyCatalogAutofill(
      blankForm({ year: '2025-26' }),
      makeCard({ year: 2025 }),
      context,
      new Set(),
    )
    expect(next.year).toBe('2025-26')
  })

  it('does not let selecting a 2025 result overwrite form year 2025-26', () => {
    const prefilled = prefillFromLinkedSet(blankForm(), context, new Set())
    expect(prefilled.year).toBe('2025-26')
    const afterSelect = applyCatalogAutofill(
      prefilled,
      makeCard({ year: 2025, year_label: null, manufacturer: 'Unknown', card_number: '—' }),
      context,
      new Set(),
    )
    expect(afterSelect.year).toBe('2025-26')
    expect(afterSelect.card_number).toBe('')
  })

  it('allows a more specific compatible provider season to replace a bare linked year', () => {
    expect(preferLinkedYear('2025-26', '2025')).toBe('2025-26')
  })
})

describe('manufacturer fallback', () => {
  it('falls back to linked manufacturer when provider manufacturer is blank/unknown', () => {
    const next = applyCatalogAutofill(
      blankForm(),
      makeCard({ manufacturer: 'Unknown' }),
      context,
      new Set(),
    )
    expect(next.manufacturer).toBe('Topps')
  })
})

describe('user edit preservation', () => {
  it('does not overwrite fields the user changed after prefill', () => {
    const dirty = new Set(['player_name', 'manufacturer'])
    const current = blankForm({
      player_name: 'My Player',
      manufacturer: 'Custom Co',
      year: '2025-26',
      set_name: 'NBA Hoops',
    })
    const next = applyCatalogAutofill(current, makeCard(), context, dirty)
    expect(next.player_name).toBe('My Player')
    expect(next.manufacturer).toBe('Custom Co')
    expect(next.card_number).toBe('148')
    expect(next.team).toBe('New York Knicks')
  })
})

describe('missing image placeholder behavior', () => {
  it('treats missing provider images as absent', () => {
    expect(catalogResultHasImage(null)).toBe(false)
    expect(catalogResultHasImage('')).toBe(false)
    expect(catalogResultHasImage('https://cdn.example/card.jpg')).toBe(true)
  })
})

describe('year submit parsing', () => {
  it('accepts season strings for API year integers', () => {
    expect(parseYearForSubmit('2025-26')).toBe(2025)
    expect(parseYearForSubmit('2025')).toBe(2025)
    expect(parseYearForSubmit('')).toBeNull()
  })
})
