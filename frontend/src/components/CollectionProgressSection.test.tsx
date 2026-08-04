import { describe, expect, it } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import {
  CollectionProgressSection,
  previewSubsets,
  previewVariants,
} from '../components/CollectionProgressSection'
import { ChecklistBrowser } from '../components/ChecklistBrowser'
import type { Card } from '../types/card'
import type { Collection } from '../types/collection'
import type {
  ChecklistItem,
  CollectionProgress,
  SubsetProgress,
} from '../types/collectionProgress'

const collection: Collection = {
  id: 'col-1',
  name: 'NBA Hoops',
  description: null,
  parent_id: null,
  card_set_id: 'set-1',
  collection_type: 'set',
  card_set: {
    id: 'set-1',
    provider: 'cardsight',
    provider_set_id: null,
    provider_release_id: 'rel-1',
    display_name: 'NBA Hoops',
    year: '2025-26',
    sport: 'Basketball',
    league: null,
    manufacturer: 'Topps',
    brand: 'Hoops',
    set_name: 'NBA Hoops',
    release_name: 'NBA Hoops',
    expected_card_count: 1040,
    image_url: null,
    catalog_set_id: 'cat-1',
    checklist_card_count: 1040,
  },
  direct_card_count: 1,
  child_count: 0,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

function makeSubset(
  name: string,
  owned: number,
  total: number,
  sort_order: number,
  checklist_group: string = 'insert',
): SubsetProgress {
  return {
    name,
    owned,
    total,
    missing: Math.max(total - owned, 0),
    percentage: total ? Math.round((owned / total) * 1000) / 10 : null,
    checklist_group,
    sort_order,
  }
}

const manySubsets: SubsetProgress[] = [
  makeSubset('Base Set', 4, 260, 0, 'base'),
  makeSubset('Base - Highlights', 0, 10, 1, 'base'),
  makeSubset('Base - All-Stars', 1, 30, 2, 'base'),
  makeSubset('Hoops Rookie Signatures', 0, 40, 3),
  makeSubset('Hoops Signs', 0, 54, 4),
  makeSubset('Hoops Rookie Duals', 0, 25, 5),
  makeSubset('Hoops Rookie Triples', 0, 10, 6),
  makeSubset('Hoops Rookie/Veteran Duals', 0, 5, 7),
  makeSubset('Hoops 1989 Signatures', 0, 59, 8),
  makeSubset('Hoops Rookie First Signs', 0, 50, 9),
  makeSubset('Hoops Hyper Signatures', 0, 47, 10),
  makeSubset('Bounce House', 0, 25, 11),
  makeSubset('Next Episode', 0, 20, 12),
  makeSubset('Dunkumentory', 0, 15, 13),
  makeSubset('Pay Attention', 0, 20, 14),
  makeSubset('Hoopers', 0, 20, 15),
  makeSubset('Finals Pursuit', 0, 100, 16),
  makeSubset('Oasis', 0, 25, 17),
  makeSubset('Joy', 0, 10, 18),
  makeSubset('Checkmate', 0, 30, 19),
  makeSubset('Hoopnotic', 0, 35, 20),
  makeSubset('Hardwired', 0, 25, 21),
  makeSubset('The Buzz', 0, 30, 22),
  makeSubset('Net 2 Net', 0, 30, 23),
  makeSubset('Jam Packed', 0, 15, 24),
  makeSubset('Block By Block', 0, 40, 25),
  makeSubset('Boom Shaka Laka', 0, 10, 26),
]

const progress: CollectionProgress = {
  collection_id: 'col-1',
  card_set_id: 'set-1',
  checklist_imported: true,
  checklist_card_count: 1040,
  unique_owned_count: 5,
  total_owned_copies: 5,
  missing_count: 1035,
  duplicate_copy_count: 0,
  unmatched_owned_count: 0,
  ambiguous_owned_count: 0,
  completion_percentage: 0.5,
  groups: {
    base: { owned: 5, total: 300, missing: 295, percentage: 1.7 },
    insert: { owned: 0, total: 740, missing: 740, percentage: 0 },
    parallel: { owned: 0, total: 0, missing: 0, percentage: null },
    other: { owned: 0, total: 0, missing: 0, percentage: null },
  },
  full_release: { owned: 5, total: 1040, missing: 1035, percentage: 0.5 },
  subsets: manySubsets,
  collection_stats_only: false,
}

const ownedCard: Card = {
  id: 'card-1',
  sport: 'basketball',
  player_name: 'Owned Player',
  year: 2025,
  manufacturer: 'Topps',
  set_name: 'NBA Hoops',
  card_number: '1',
  team: 'NYK',
  subset: 'Base Set',
  parallel: null,
  condition: 'Near Mint',
  purchase_price: '5.00',
  purchase_date: null,
  estimated_value: '8.00',
  storage_location: 'Binder A',
  quantity: 2,
  rookie_card: false,
  autograph: false,
  memorabilia: false,
  serial_number: null,
  serial_total: null,
  favorite: false,
  for_trade: false,
  for_sale: false,
  wishlist: false,
  collection_id: 'col-1',
  image_url: null,
  local_image_path: null,
  local_image_thumb_path: null,
  notes: null,
  grading_company: null,
  grade: null,
  catalog_provider: null,
  catalog_card_id: null,
  valuation_source: null,
  valuation_updated_at: null,
  valuation_confidence: null,
  valuation_is_manual: false,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

describe('previewSubsets', () => {
  it('prioritizes owned subsets then checklist order within the limit', () => {
    const preview = previewSubsets(manySubsets, 8)
    expect(preview).toHaveLength(8)
    expect(preview.map((item) => item.name)).toEqual([
      'Base Set',
      'Base - All-Stars',
      'Base - Highlights',
      'Hoops Rookie Signatures',
      'Hoops Signs',
      'Hoops Rookie Duals',
      'Hoops Rookie Triples',
      'Hoops Rookie/Veteran Duals',
    ])
    expect(preview.some((item) => item.name === 'Jam Packed')).toBe(false)
  })

  it('hides zero-progress variants until expanded', () => {
    const variants = [
      {
        id: '1',
        name: 'Standard',
        variant_type: 'standard',
        is_standard: true,
        serial_limit: null,
        one_of_one: false,
        owned: 2,
        total: 15,
        missing: 13,
        percentage: 13.3,
        active: true,
      },
      {
        id: '2',
        name: 'Green Hoops',
        variant_type: 'parallel',
        is_standard: false,
        serial_limit: null,
        one_of_one: false,
        owned: 1,
        total: 15,
        missing: 14,
        percentage: 6.7,
        active: true,
      },
      {
        id: '3',
        name: 'Orange Hoops',
        variant_type: 'parallel',
        is_standard: false,
        serial_limit: null,
        one_of_one: false,
        owned: 0,
        total: 15,
        missing: 15,
        percentage: 0,
        active: false,
      },
    ]
    const collapsed = previewVariants(variants, false)
    expect(collapsed.map((v) => v.name)).toEqual(['Standard', 'Green Hoops'])
    expect(previewVariants(variants, true).map((v) => v.name)).toEqual([
      'Standard',
      'Green Hoops',
      'Orange Hoops',
    ])
  })
})

describe('CollectionProgressSection', () => {
  it('collapses subset list and expands to show every subset including Jam Packed', () => {
    render(
      <CollectionProgressSection collection={collection} progress={progress} />,
    )
    expect(screen.getByText('Progress')).toBeTruthy()
    expect(screen.getByText('5 / 1040')).toBeTruthy()
    expect(screen.getByText('By subset')).toBeTruthy()
    expect(screen.getByText('Base Set')).toBeTruthy()
    expect(screen.getByText('Base - All-Stars')).toBeTruthy()
    expect(screen.queryByText('Jam Packed')).toBeNull()
    expect(screen.getByRole('button', { name: 'Show all 27 subsets' })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Show all 27 subsets' }))
    expect(screen.getByText('Jam Packed')).toBeTruthy()
    const jamRow = screen.getByText('Jam Packed').closest('.subset-row')
    expect(jamRow?.textContent).toContain('0 / 15')
    expect(screen.getByText('Boom Shaka Laka')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Show fewer' })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Show fewer' }))
    expect(screen.queryByText('Jam Packed')).toBeNull()
    expect(screen.getByRole('button', { name: 'Show all 27 subsets' })).toBeTruthy()
  })

  it('keeps unmatched and needs-review out of the progress surface', () => {
    render(
      <CollectionProgressSection
        collection={collection}
        progress={{
          ...progress,
          unmatched_owned_count: 3,
          ambiguous_owned_count: 2,
        }}
      />,
    )
    expect(screen.queryByText('Unmatched Cards')).toBeNull()
    expect(screen.queryByText('Needs Review')).toBeNull()
  })

  it('shows no-checklist import actions instead of fake completion', () => {
    render(
      <CollectionProgressSection
        collection={collection}
        progress={{
          ...progress,
          checklist_imported: false,
          collection_stats_only: true,
          completion_percentage: null,
          checklist_card_count: 0,
          subsets: [],
        }}
        onUploadChecklist={() => undefined}
        onSearchOnline={() => undefined}
      />,
    )
    expect(
      screen.getByText(/Upload a checklist to track completion/i),
    ).toBeTruthy()
    expect(screen.getByText('Import Set')).toBeTruthy()
    expect(screen.getByText('Find online')).toBeTruthy()
  })

  it('handles loading and error states', () => {
    const { rerender } = render(
      <CollectionProgressSection
        collection={collection}
        progress={null}
        loading
      />,
    )
    expect(screen.getByText('Loading progress…')).toBeTruthy()
    rerender(
      <CollectionProgressSection
        collection={collection}
        progress={null}
        error="Boom"
      />,
    )
    expect(screen.getByRole('alert')).toBeTruthy()
  })
})

describe('ChecklistBrowser', () => {
  const items: ChecklistItem[] = [
    {
      id: 'chk-1',
      card_number: '1',
      player_name: 'Owned Player',
      team: 'NYK',
      subset: 'Base Set',
      parallel: null,
      group: 'base',
      image_url: null,
      owned: true,
      owned_quantity: 2,
      owned_card_ids: ['card-1'],
      match_method: 'exact_number',
      ambiguous: false,
      source_record_id: 'src-1',
    },
    {
      id: 'chk-2',
      card_number: '2',
      player_name: 'Missing Player',
      team: 'BOS',
      subset: 'Base Set',
      parallel: null,
      group: 'base',
      image_url: null,
      owned: false,
      owned_quantity: 0,
      owned_card_ids: [],
      match_method: null,
      ambiguous: false,
      source_record_id: 'src-2',
    },
  ]

  it('shows missing entries and Add Copy action', () => {
    render(
      <MemoryRouter>
        <ChecklistBrowser
          collection={collection}
          tab="missing"
          items={[items[1]]}
          total={1}
          page={1}
          pageSize={50}
          filters={{ status: 'missing', group: 'all', page: 1, page_size: 50 }}
          loading={false}
          error={null}
          ownedCardsById={new Map()}
          onTabChange={() => undefined}
          onFiltersChange={() => undefined}
          onPageChange={() => undefined}
          onRetry={() => undefined}
          onAddCopy={() => undefined}
          myCardsContent={<div>My cards</div>}
        />
      </MemoryRouter>,
    )
    expect(screen.getByText('Missing Player')).toBeTruthy()
    expect(screen.queryByText('Owned Player')).toBeNull()
    const add = screen.getByRole('button', { name: 'Add Copy' })
    expect(add).toBeTruthy()
  })

  it('groups duplicates by checklist entry', () => {
    render(
      <MemoryRouter>
        <ChecklistBrowser
          collection={collection}
          tab="duplicates"
          items={[items[0]]}
          total={1}
          page={1}
          pageSize={50}
          filters={{ status: 'duplicates', group: 'all', page: 1, page_size: 50 }}
          loading={false}
          error={null}
          ownedCardsById={new Map([['card-1', ownedCard]])}
          onTabChange={() => undefined}
          onFiltersChange={() => undefined}
          onPageChange={() => undefined}
          onRetry={() => undefined}
          myCardsContent={<div>My cards</div>}
        />
      </MemoryRouter>,
    )
    expect(screen.getByText(/qty 2/)).toBeTruthy()
    expect(screen.getByText('Near Mint')).toBeTruthy()
    expect(screen.getByText('Binder A')).toBeTruthy()
  })
})
