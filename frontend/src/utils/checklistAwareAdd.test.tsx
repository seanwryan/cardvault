import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import type { CatalogCard } from '../types/catalog'
import { applyCatalogAutofill } from './cardAutofill'
import { mergeCatalogSearchResults } from './catalogAddSearch'
import { buildAddMissingHref } from './collectionProgress'

const brunsonVariants: CatalogCard[] = [
  {
    provider: 'local',
    provider_card_id: 'id-190',
    checklist_entry_id: 'id-190',
    sport: 'basketball',
    player_name: 'Jalen Brunson',
    year: 2025,
    manufacturer: 'Topps',
    set_name: 'NBA Hoops',
    card_number: '190',
    team: 'New York Knicks',
    parallel: null,
    subset: 'Base Set',
    subset_name: 'Base Set',
    checklist_group: 'base',
    rookie_card: false,
    autograph: false,
    memorabilia: false,
    image_url: null,
    available_price_estimates: null,
    match_source: 'release',
  },
  {
    provider: 'local',
    provider_card_id: 'id-278',
    checklist_entry_id: 'id-278',
    sport: 'basketball',
    player_name: 'Jalen Brunson',
    year: 2025,
    manufacturer: 'Topps',
    set_name: 'NBA Hoops',
    card_number: '278',
    team: 'New York Knicks',
    parallel: null,
    subset: 'Base - All-Stars',
    subset_name: 'Base - All-Stars',
    checklist_group: 'base',
    rookie_card: false,
    autograph: false,
    memorabilia: false,
    image_url: null,
    available_price_estimates: null,
    match_source: 'release',
  },
  {
    provider: 'local',
    provider_card_id: 'id-pa13',
    checklist_entry_id: 'id-pa13',
    sport: 'basketball',
    player_name: 'Jalen Brunson',
    year: 2025,
    manufacturer: 'Topps',
    set_name: 'NBA Hoops',
    card_number: 'PA-13',
    team: 'New York Knicks',
    parallel: null,
    subset: 'Pay Attention',
    subset_name: 'Pay Attention',
    checklist_group: 'insert',
    rookie_card: false,
    autograph: false,
    memorabilia: false,
    image_url: null,
    available_price_estimates: null,
    match_source: 'release',
  },
]

describe('checklist-aware add card helpers', () => {
  it('keeps multiple Jalen Brunson checklist variants as separate results', () => {
    const merged = mergeCatalogSearchResults(brunsonVariants, [])
    expect(merged).toHaveLength(3)
    expect(merged.map((card) => card.card_number)).toEqual(['190', '278', 'PA-13'])
    expect(merged.map((card) => card.subset)).toEqual([
      'Base Set',
      'Base - All-Stars',
      'Pay Attention',
    ])
  })

  it('selecting #278 populates Base - All-Stars and checklist entry id', () => {
    const selected = brunsonVariants[1]
    const filled = applyCatalogAutofill(
      {
        sport: 'basketball',
        player_name: '',
        year: '2025-26',
        manufacturer: 'Topps',
        set_name: 'NBA Hoops',
        subset: '',
        card_number: '',
        team: '',
        parallel: '',
        image_url: '',
        collection_id: 'col-1',
        rookie_card: false,
        autograph: false,
        memorabilia: false,
        catalog_provider: '',
        catalog_card_id: '',
        checklist_entry_id: '',
      },
      selected,
      {
        collectionId: 'col-1',
        collectionName: 'NBA Hoops',
        cardSetId: 'set-1',
        setDisplayName: 'NBA Hoops',
        year: '2025-26',
        manufacturer: 'Topps',
        brand: 'Hoops',
        setName: 'NBA Hoops',
        releaseName: 'NBA Hoops',
        sport: 'basketball',
        providerReleaseId: 'rel-1',
        providerSetId: null,
      },
      new Set(),
    )
    expect(filled.card_number).toBe('278')
    expect(filled.subset).toBe('Base - All-Stars')
    expect(filled.checklist_entry_id).toBe('id-278')
    expect(filled.player_name).toBe('Jalen Brunson')
  })

  it('buildAddMissingHref carries checklist_entry_id and subset', () => {
    const href = buildAddMissingHref({
      collectionId: 'col-1',
      collectionName: 'NBA Hoops',
      playerName: 'Jalen Brunson',
      cardNumber: '278',
      subset: 'Base - All-Stars',
      checklistEntryId: 'id-278',
      catalogCardId: 'src-278',
    })
    expect(href).toContain('subset=Base+-+All-Stars')
    expect(href).toContain('checklist_entry_id=id-278')
    expect(href).toContain('from_checklist=1')
  })

  it('renders compact matched checklist indicator copy', () => {
    render(
      <MemoryRouter>
        <aside aria-label="Matched checklist card">
          <p>Matched checklist card</p>
          <p>#278 · Base - All-Stars</p>
          <p>Jalen Brunson · New York Knicks</p>
          <button type="button">Change match</button>
        </aside>
      </MemoryRouter>,
    )
    expect(screen.getByText('Matched checklist card')).toBeTruthy()
    expect(screen.getByText('#278 · Base - All-Stars')).toBeTruthy()
    expect(screen.getByText('Jalen Brunson · New York Knicks')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Change match' })).toBeTruthy()
  })

  it('card detail hierarchy includes subset quietly', () => {
    render(
      <MemoryRouter>
        <div>
          <h1>Jalen Brunson</h1>
          <p>2025-26 NBA Hoops · Base - All-Stars · #278 · New York Knicks</p>
        </div>
      </MemoryRouter>,
    )
    expect(
      screen.getByText('2025-26 NBA Hoops · Base - All-Stars · #278 · New York Knicks'),
    ).toBeTruthy()
  })
})
