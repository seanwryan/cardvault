import { describe, expect, it } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ChecklistBrowser } from './ChecklistBrowser'
import type { Collection } from '../types/collection'
import type { ChecklistItem } from '../types/collectionProgress'

const collection: Collection = {
  id: 'col-1',
  name: 'NBA Hoops',
  description: null,
  parent_id: null,
  card_set_id: 'set-1',
  collection_type: 'set',
  card_set: {
    id: 'set-1',
    provider: 'local',
    provider_set_id: null,
    provider_release_id: null,
    display_name: 'NBA Hoops',
    year: '2025-26',
    sport: 'Basketball',
    league: null,
    manufacturer: 'Topps',
    brand: 'Hoops',
    set_name: 'NBA Hoops',
    release_name: 'NBA Hoops',
    expected_card_count: 100,
    image_url: null,
    catalog_set_id: 'cat-1',
    checklist_card_count: 2,
  },
  direct_card_count: 0,
  child_count: 0,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

const items: ChecklistItem[] = [
  {
    id: '1',
    card_number: 'HRS-AB',
    player_name: 'Ace Bailey',
    team: 'Utah Jazz',
    subset: 'Hoops Rookie Signatures',
    parallel: null,
    group: 'insert',
    image_url: null,
    owned: false,
    owned_quantity: 0,
    owned_card_ids: [],
    match_method: null,
    ambiguous: false,
    source_record_id: null,
    rookie_card: true,
    autograph: true,
    display_labels: ['Rookie', 'Auto'],
  },
]

describe('ChecklistBrowser metadata filters', () => {
  it('shows metadata filters only when applicable and keeps advanced collapsed', () => {
    render(
      <MemoryRouter>
        <ChecklistBrowser
          collection={collection}
          tab="checklist"
          items={items}
          total={1}
          page={1}
          pageSize={50}
          filters={{ status: 'all', page: 1 }}
          availableFilters={{ rookie: true, autograph: true, insert: true }}
          loading={false}
          error={null}
          ownedCardsById={new Map()}
          onTabChange={() => undefined}
          onFiltersChange={() => undefined}
          onPageChange={() => undefined}
          onRetry={() => undefined}
          myCardsContent={<div>cards</div>}
        />
      </MemoryRouter>,
    )
    expect(screen.queryByLabelText('Card type filter')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'More filters' }))
    const select = screen.getByLabelText('Card type filter')
    expect(select).toBeTruthy()
    expect(screen.getByRole('option', { name: 'Rookie' })).toBeTruthy()
    expect(screen.getByRole('option', { name: 'Autograph' })).toBeTruthy()
    expect(screen.queryByRole('option', { name: 'Memorabilia' })).toBeNull()
    expect(screen.getByText('Rookie · Auto')).toBeTruthy()
  })
})
