/** Helpers for set collection progress display (local checklist only). */

import type {
  CollectionProgress,
  GroupProgress,
  TrackedSetProgress,
} from '../types/collectionProgress'

export type ProgressDisplayMode = 'base' | 'full'

export function formatProgressRatio(owned: number, total: number): string {
  return `${owned} / ${total}`
}

export function formatProgressPercent(percentage: number | null): string {
  if (percentage == null) return '—'
  return `${percentage}%`
}

export function progressBarValue(percentage: number | null): number {
  if (percentage == null || Number.isNaN(percentage)) return 0
  return Math.max(0, Math.min(100, percentage))
}

export function compactSetProgressLabel(
  set: TrackedSetProgress,
  mode: ProgressDisplayMode = 'base',
): string {
  if (mode === 'full') {
    const pct = formatProgressPercent(set.full_percentage)
    return `${set.full_owned} / ${set.full_total} · ${pct}`
  }
  const pct = formatProgressPercent(set.base_percentage)
  return `${set.base_owned} / ${set.base_total} base · ${pct}`
}

export function emptyGroup(): GroupProgress {
  return { owned: 0, total: 0, missing: 0, percentage: null }
}

export function shouldShowUnmatched(progress: CollectionProgress): boolean {
  return progress.unmatched_owned_count > 0
}

export function shouldShowNeedsReview(progress: CollectionProgress): boolean {
  return progress.ambiguous_owned_count > 0
}

export function buildAddMissingHref(args: {
  collectionId: string
  collectionName: string
  year?: string | null
  manufacturer?: string | null
  brand?: string | null
  setName?: string | null
  releaseName?: string | null
  setDisplayName?: string | null
  sport?: string | null
  providerReleaseId?: string | null
  providerSetId?: string | null
  playerName?: string | null
  cardNumber?: string | null
  team?: string | null
  subset?: string | null
  parallel?: string | null
  imageUrl?: string | null
  catalogProvider?: string | null
  catalogCardId?: string | null
  checklistEntryId?: string | null
}): string {
  const params = new URLSearchParams({
    collection_id: args.collectionId,
    from_checklist: '1',
  })
  if (args.collectionName) params.set('collection_name', args.collectionName)
  if (args.year) params.set('year', args.year)
  if (args.manufacturer) params.set('manufacturer', args.manufacturer)
  if (args.brand) params.set('brand', args.brand)
  if (args.setName) params.set('set_name', args.setName)
  if (args.releaseName) params.set('release_name', args.releaseName)
  if (args.setDisplayName) params.set('set_display_name', args.setDisplayName)
  if (args.sport) params.set('sport', args.sport)
  if (args.providerReleaseId) params.set('provider_release_id', args.providerReleaseId)
  if (args.providerSetId) params.set('provider_set_id', args.providerSetId)
  if (args.playerName) params.set('player_name', args.playerName)
  if (args.cardNumber) params.set('card_number', args.cardNumber)
  if (args.team) params.set('team', args.team)
  if (args.subset) params.set('subset', args.subset)
  if (args.parallel) params.set('parallel', args.parallel)
  if (args.imageUrl) params.set('image_url', args.imageUrl)
  if (args.catalogProvider) params.set('catalog_provider', args.catalogProvider)
  if (args.catalogCardId) params.set('catalog_card_id', args.catalogCardId)
  if (args.checklistEntryId) params.set('checklist_entry_id', args.checklistEntryId)
  return `/cards/new?${params.toString()}`
}
