import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import type { ComponentProps } from 'react'
import { FastAddPanel } from './FastAddPanel'
import type { Collection } from '../types/collection'
import type {
  FastEntryCreateResponse,
  FastEntryResult,
  FastEntrySearchResponse,
} from '../types/fastEntry'

const searchFastEntry = vi.fn()
const createFastEntry = vi.fn()
const undoFastEntry = vi.fn()

vi.mock('../api/collections', () => ({
  searchFastEntry: (...args: unknown[]) => searchFastEntry(...args),
  createFastEntry: (...args: unknown[]) => createFastEntry(...args),
  undoFastEntry: (...args: unknown[]) => undoFastEntry(...args),
}))

vi.mock('../utils/usageSession', () => ({
  recordSessionCardAdded: vi.fn(),
}))

vi.mock('../utils/debounce', () => ({
  useDebouncedValue: <T,>(value: T) => value,
}))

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
    expected_card_count: 971,
    image_url: null,
    catalog_set_id: 'cat-1',
    checklist_card_count: 971,
  },
  direct_card_count: 0,
  child_count: 0,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

function result(
  partial: Partial<FastEntryResult> &
    Pick<FastEntryResult, 'checklist_entry_id' | 'card_number' | 'player_name'>,
): FastEntryResult {
  return {
    team: 'New York Knicks',
    subset: 'Base - All-Stars',
    parallel: null,
    checklist_group: 'base',
    source_record_id: 'src',
    already_owned: false,
    owned_quantity: 0,
    owned_card_id: null,
    match_kind: 'exact_number',
    score: 100,
    ...partial,
  }
}

function searchResponse(
  overrides: Partial<FastEntrySearchResponse> & { results: FastEntryResult[] },
): FastEntrySearchResponse {
  const { results, ...rest } = overrides
  return {
    collection_id: 'col-1',
    checklist_imported: true,
    query: '278',
    normalized_query: '278',
    exact_match: true,
    ambiguous: false,
    message: null,
    results,
    ...rest,
  }
}

function createResponse(
  overrides: Partial<FastEntryCreateResponse> = {},
): FastEntryCreateResponse {
  return {
    action: 'created',
    card_id: 'card-278',
    checklist_entry_id: 'id-278',
    card_number: '278',
    player_name: 'Jalen Brunson',
    subset: 'Base - All-Stars',
    team: 'New York Knicks',
    quantity: 1,
    confirmation: 'Added #278 · Jalen Brunson',
    progress: {},
    unique_owned_count: 1,
    total_owned_copies: 1,
    missing_count: 970,
    ...overrides,
  }
}

function renderPanel(props: Partial<ComponentProps<typeof FastAddPanel>> = {}) {
  const onAdded = vi.fn()
  const onClose = vi.fn()
  const view = render(
    <MemoryRouter>
      <FastAddPanel
        open
        collection={collection}
        hasChecklist
        onClose={onClose}
        onAdded={onAdded}
        {...props}
      />
    </MemoryRouter>,
  )
  return { ...view, onAdded, onClose }
}

describe('FastAddPanel', () => {
  beforeEach(() => {
    searchFastEntry.mockReset()
    createFastEntry.mockReset()
    undoFastEntry.mockReset()
  })

  afterEach(() => {
    cleanup()
  })

  it('autofocuses the card number input when opened', async () => {
    renderPanel()
    const input = screen.getByPlaceholderText('Number, player, subset, or team')
    await waitFor(() => expect(document.activeElement).toBe(input))
  })

  it('adds an exact unique match on Enter and keeps focus', async () => {
    const entry = result({
      checklist_entry_id: 'id-278',
      card_number: '278',
      player_name: 'Jalen Brunson',
    })
    searchFastEntry.mockResolvedValue(
      searchResponse({ results: [entry], exact_match: true, ambiguous: false }),
    )
    createFastEntry.mockResolvedValue(createResponse())
    const { onAdded } = renderPanel()

    const input = screen.getByPlaceholderText('Number, player, subset, or team')
    fireEvent.change(input, { target: { value: '278' } })
    await waitFor(() => expect(searchFastEntry).toHaveBeenCalledWith('col-1', '278'))

    fireEvent.keyDown(input, { key: 'Enter' })
    await waitFor(() =>
      expect(createFastEntry).toHaveBeenCalledWith('col-1', {
        checklist_entry_id: 'id-278',
        duplicate_behavior: 'increment_quantity',
      }),
    )
    await waitFor(() => expect(onAdded).toHaveBeenCalled())
    expect(screen.getByText('Added #278 · Jalen Brunson')).toBeTruthy()
    expect((input as HTMLInputElement).value).toBe('')
    await waitFor(() => expect(document.activeElement).toBe(input))
    expect(searchFastEntry.mock.calls.every((call) => call[0] === 'col-1')).toBe(true)
  })

  it('requires selection for ambiguous matches', async () => {
    const rows = [
      result({
        checklist_entry_id: 'id-h9-a',
        card_number: 'H-9',
        player_name: 'Jalen Brunson',
        subset: 'Hoopers',
      }),
      result({
        checklist_entry_id: 'id-h9-b',
        card_number: 'H-9',
        player_name: 'Another Player',
        subset: 'Another subset',
        team: 'BOS',
      }),
    ]
    searchFastEntry.mockResolvedValue(
      searchResponse({
        query: 'H-9',
        normalized_query: 'h-9',
        exact_match: false,
        ambiguous: true,
        results: rows,
      }),
    )
    createFastEntry.mockResolvedValue(
      createResponse({
        card_id: 'card-h9',
        checklist_entry_id: 'id-h9-b',
        card_number: 'H-9',
        player_name: 'Another Player',
        confirmation: 'Added #H-9 · Another Player',
      }),
    )
    renderPanel()

    const input = screen.getByPlaceholderText('Number, player, subset, or team')
    fireEvent.change(input, { target: { value: 'H-9' } })
    expect((await screen.findAllByText('H-9')).length).toBeGreaterThan(1)
    expect(screen.getByText('Jalen Brunson')).toBeTruthy()
    expect(screen.getByText('Another Player')).toBeTruthy()
    expect(createFastEntry).not.toHaveBeenCalled()

    fireEvent.keyDown(input, { key: 'ArrowDown' })
    fireEvent.keyDown(input, { key: 'Enter' })
    await waitFor(() =>
      expect(createFastEntry).toHaveBeenCalledWith('col-1', {
        checklist_entry_id: 'id-h9-b',
        duplicate_behavior: 'increment_quantity',
      }),
    )
  })

  it('shows already owned quantity and add another', async () => {
    const entry = result({
      checklist_entry_id: 'id-278',
      card_number: '278',
      player_name: 'Jalen Brunson',
      already_owned: true,
      owned_quantity: 1,
      owned_card_id: 'card-278',
    })
    searchFastEntry.mockResolvedValue(
      searchResponse({ results: [entry], exact_match: true }),
    )
    createFastEntry.mockResolvedValue(
      createResponse({
        action: 'quantity_incremented',
        quantity: 2,
        confirmation: 'Quantity → 2 · #278 · Jalen Brunson',
      }),
    )
    renderPanel()

    const input = screen.getByPlaceholderText('Number, player, subset, or team')
    fireEvent.change(input, { target: { value: '278' } })
    await waitFor(() => expect(searchFastEntry).toHaveBeenCalled())
    fireEvent.keyDown(input, { key: 'Enter' })

    expect(await screen.findByText('Already owned')).toBeTruthy()
    expect(screen.getByText('Quantity: 1')).toBeTruthy()
    expect(createFastEntry).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: 'Add another' }))
    await waitFor(() =>
      expect(createFastEntry).toHaveBeenCalledWith('col-1', {
        checklist_entry_id: 'id-278',
        duplicate_behavior: 'increment_quantity',
      }),
    )
  })

  it('links Add Copy… with checklist identity', async () => {
    const entry = result({
      checklist_entry_id: 'id-278',
      card_number: '278',
      player_name: 'Jalen Brunson',
    })
    searchFastEntry.mockResolvedValue(searchResponse({ results: [entry] }))
    renderPanel()

    const input = screen.getByPlaceholderText('Number, player, subset, or team')
    fireEvent.change(input, { target: { value: '278' } })
    await screen.findByText('278')
    expect(screen.getByText('Jalen Brunson')).toBeTruthy()

    const details = screen.getByRole('link', { name: 'Add Copy…' })
    expect(details.getAttribute('href')).toContain('checklist_entry_id=id-278')
    expect(details.getAttribute('href')).toContain('card_number=278')
  })

  it('offers checklist upload when no checklist is imported', () => {
    const onOpenUploadChecklist = vi.fn()
    renderPanel({ hasChecklist: false, onOpenUploadChecklist })

    expect(
      screen.getByText('Fast Add works with an imported checklist.'),
    ).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Import Set' }))
    expect(onOpenUploadChecklist).toHaveBeenCalled()
    expect(screen.getByRole('link', { name: 'Add manually' })).toBeTruthy()
    expect(searchFastEntry).not.toHaveBeenCalled()
  })

  it('shows distinguishing labels only when present', async () => {
    const entry = result({
      checklist_entry_id: 'id-hrs',
      card_number: 'HRS-AB',
      player_name: 'Ace Bailey',
      subset: 'Hoops Rookie Signatures',
      team: 'Utah Jazz',
      rookie_card: true,
      autograph: true,
      display_labels: ['Rookie', 'Auto'],
    })
    searchFastEntry.mockResolvedValue(
      searchResponse({
        query: 'HRS-AB',
        results: [entry],
        exact_match: true,
      }),
    )
    renderPanel()
    fireEvent.change(screen.getByPlaceholderText('Number, player, subset, or team'), {
      target: { value: 'HRS-AB' },
    })
    expect(await screen.findByText('HRS-AB')).toBeTruthy()
    expect(screen.getByText('Ace Bailey')).toBeTruthy()
    expect(screen.getByText('Missing')).toBeTruthy()
    expect(screen.getByText('Hoops Rookie Signatures · Utah Jazz')).toBeTruthy()
  })

  it('keeps unique exact-number entry one-step', async () => {
    const entry = result({
      checklist_entry_id: 'id-278',
      card_number: '278',
      player_name: 'Jalen Brunson',
    })
    searchFastEntry.mockResolvedValue(
      searchResponse({ results: [entry], exact_match: true }),
    )
    createFastEntry.mockResolvedValue(createResponse())
    renderPanel()
    const input = screen.getByPlaceholderText('Number, player, subset, or team')
    fireEvent.change(input, { target: { value: '278' } })
    await waitFor(() => expect(searchFastEntry).toHaveBeenCalled())
    fireEvent.keyDown(input, { key: 'Enter' })
    await waitFor(() => expect(createFastEntry).toHaveBeenCalledTimes(1))
    expect(screen.queryByRole('button', { name: 'Confirm add' })).toBeNull()
  })
})
