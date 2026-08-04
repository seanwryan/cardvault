import { describe, expect, it } from 'vitest'
import type { CollectionProgress, TrackedSetProgress } from '../types/collectionProgress'
import {
  buildAddMissingHref,
  compactSetProgressLabel,
  formatProgressPercent,
  formatProgressRatio,
  progressBarValue,
  shouldShowNeedsReview,
  shouldShowUnmatched,
} from './collectionProgress'

const progress: CollectionProgress = {
  collection_id: 'c1',
  card_set_id: 's1',
  checklist_imported: true,
  checklist_card_count: 300,
  unique_owned_count: 42,
  total_owned_copies: 48,
  missing_count: 258,
  duplicate_copy_count: 6,
  unmatched_owned_count: 2,
  ambiguous_owned_count: 1,
  completion_percentage: 14,
  groups: {
    base: { owned: 42, total: 300, missing: 258, percentage: 14 },
    insert: { owned: 4, total: 100, missing: 96, percentage: 4 },
    parallel: { owned: 2, total: 500, missing: 498, percentage: 0.4 },
    other: { owned: 0, total: 71, missing: 71, percentage: 0 },
  },
  full_release: { owned: 48, total: 971, missing: 923, percentage: 4.9 },
  subsets: [],
  collection_stats_only: false,
}

const tracked: TrackedSetProgress = {
  collection_id: 'c1',
  collection_name: 'NBA Hoops',
  card_set_id: 's1',
  display_name: 'NBA Hoops',
  base_owned: 42,
  base_total: 300,
  base_percentage: 14,
  full_owned: 48,
  full_total: 971,
  full_percentage: 4.9,
  missing_count: 923,
  completion_percentage: 4.9,
}

describe('collectionProgress utils', () => {
  it('formats base and full-release ratios distinctly', () => {
    expect(formatProgressRatio(42, 300)).toBe('42 / 300')
    expect(formatProgressRatio(48, 971)).toBe('48 / 971')
    expect(formatProgressPercent(14)).toBe('14%')
    expect(formatProgressPercent(null)).toBe('—')
    expect(progressBarValue(null)).toBe(0)
    expect(progressBarValue(14)).toBe(14)
  })

  it('builds compact tree labels for base and full modes', () => {
    expect(compactSetProgressLabel(tracked, 'base')).toBe('42 / 300 base · 14%')
    expect(compactSetProgressLabel(tracked, 'full')).toBe('48 / 971 · 4.9%')
  })

  it('shows unmatched and needs-review only when needed', () => {
    expect(shouldShowUnmatched(progress)).toBe(true)
    expect(shouldShowNeedsReview(progress)).toBe(true)
    expect(
      shouldShowUnmatched({ ...progress, unmatched_owned_count: 0 }),
    ).toBe(false)
    expect(
      shouldShowNeedsReview({ ...progress, ambiguous_owned_count: 0 }),
    ).toBe(false)
  })

  it('builds Add Card href with checklist metadata and no external hints beyond local fields', () => {
    const href = buildAddMissingHref({
      collectionId: 'col-1',
      collectionName: 'Hoops',
      year: '2025-26',
      manufacturer: 'Topps',
      setName: 'NBA Hoops',
      playerName: 'Mitchell Robinson',
      cardNumber: '148',
      team: 'NYK',
      subset: 'Base Set',
      catalogProvider: 'cardsight',
      catalogCardId: 'cs-148',
    })
    expect(href).toContain('from_checklist=1')
    expect(href).toContain('player_name=Mitchell+Robinson')
    expect(href).toContain('card_number=148')
    expect(href).toContain('subset=Base+Set')
    expect(href).toContain('catalog_card_id=cs-148')
  })
})
