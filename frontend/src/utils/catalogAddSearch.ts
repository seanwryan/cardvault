import type { CatalogCard } from '../types/catalog'
import type { CardSetSummary, Collection } from '../types/collection'

export const ADD_CARD_ACTION_LABEL = 'Add this card'
export const FROM_THIS_SET_LABEL = 'From this set.'
export const CARD_NUMBER_UNAVAILABLE_MSG =
  'Card number unavailable from provider.'

export interface SetBackedAddContext {
  collectionId: string
  collectionName: string
  cardSetId: string | null
  setDisplayName: string
  year: string | null
  manufacturer: string | null
  brand: string | null
  setName: string | null
  releaseName: string | null
  sport: string | null
  providerReleaseId: string | null
  providerSetId: string | null
}

export type CatalogMatchTier =
  | 'release'
  | 'year_set'
  | 'player_number'
  | 'broader'

export interface RankedCatalogCard {
  card: CatalogCard
  tier: CatalogMatchTier
  score: number
  matchesCurrentSet: boolean
  exactCardNumber: boolean
  primaryActionLabel: typeof ADD_CARD_ACTION_LABEL
}

export interface CatalogSearchInput {
  freeText: string
  playerName: string
  cardNumber: string
}

/** True when Add Card was opened from a set-backed collection. */
export function isSetBackedAddContext(
  context: SetBackedAddContext | null | undefined,
): context is SetBackedAddContext {
  return Boolean(context?.collectionId && context.setDisplayName)
}

export function setContextFromCollection(
  collection: Collection,
): SetBackedAddContext | null {
  if (collection.collection_type !== 'set' || !collection.card_set) {
    return null
  }
  return setContextFromCardSet(collection.id, collection.name, collection.card_set)
}

export function setContextFromCardSet(
  collectionId: string,
  collectionName: string,
  set: CardSetSummary,
): SetBackedAddContext {
  const setDisplayName =
    set.display_name ||
    set.release_name ||
    set.set_name ||
    collectionName

  return {
    collectionId,
    collectionName,
    cardSetId: set.id,
    setDisplayName,
    year: blankToNull(set.year),
    manufacturer: blankToNull(set.manufacturer),
    brand: blankToNull(set.brand),
    setName: blankToNull(set.set_name),
    releaseName: blankToNull(set.release_name),
    sport: blankToNull(set.sport),
    providerReleaseId: blankToNull(set.provider_release_id),
    providerSetId: blankToNull(set.provider_set_id),
  }
}

export function setContextLabel(context: SetBackedAddContext): string {
  const year = context.year?.trim()
  if (year) return `${context.setDisplayName} ${year}`
  return context.setDisplayName
}

/**
 * Build a single catalog `q` string. Set metadata is appended only when the
 * user has typed something — no search on empty open.
 */
export function buildCatalogSearchQuery(
  input: CatalogSearchInput,
  context: SetBackedAddContext | null,
): string | null {
  const freeText = input.freeText.trim()
  const playerName = input.playerName.trim()
  const cardNumber = input.cardNumber.trim()

  const hasUserInput =
    freeText.length >= 2 || playerName.length >= 2 || cardNumber.length >= 1
  if (!hasUserInput) return null

  const parts: string[] = []
  if (playerName) parts.push(playerName)
  if (cardNumber) parts.push(cardNumber)
  if (freeText) parts.push(freeText)

  if (context) {
    if (context.year) parts.push(context.year)
    const setTerm =
      context.releaseName || context.setName || context.setDisplayName
    if (setTerm) parts.push(setTerm)
    if (context.manufacturer) parts.push(context.manufacturer)
    else if (context.brand) parts.push(context.brand)
    if (context.sport) parts.push(context.sport)
  }

  return parts.join(' ').replace(/\s+/g, ' ').trim() || null
}

export function normalizeCardNumber(value: string | null | undefined): string {
  return (value ?? '').trim().replace(/^#/, '').toLowerCase()
}

export function isPlaceholderYear(year: number | null | undefined): boolean {
  return year == null || year === 0
}

export function isPlaceholderCardNumber(
  value: string | null | undefined,
): boolean {
  const trimmed = (value ?? '').trim()
  return (
    !trimmed ||
    trimmed === '—' ||
    trimmed === '-' ||
    trimmed === '–' ||
    trimmed === '0' ||
    trimmed.toLowerCase() === 'unknown'
  )
}

export function isPlaceholderText(value: string | null | undefined): boolean {
  const trimmed = (value ?? '').trim()
  return !trimmed || trimmed.toLowerCase() === 'unknown'
}

export function displayYear(year: number | null | undefined): string | null {
  if (isPlaceholderYear(year)) return null
  return String(year)
}

export function displayCardNumber(
  value: string | null | undefined,
): string | null {
  if (isPlaceholderCardNumber(value)) return null
  return (value ?? '').trim()
}

export function displayManufacturer(
  value: string | null | undefined,
): string | null {
  if (isPlaceholderText(value)) return null
  return (value ?? '').trim()
}

export function displaySetName(value: string | null | undefined): string | null {
  if (isPlaceholderText(value)) return null
  return (value ?? '').trim()
}

export function displayOptional(value: string | null | undefined): string | null {
  const trimmed = (value ?? '').trim()
  return trimmed || null
}

export function formatCatalogResultMeta(card: CatalogCard): string {
  const parts = [
    displayYear(card.year),
    displayManufacturer(card.manufacturer),
    displaySetName(card.set_name),
  ].filter(Boolean)
  const number = displayCardNumber(card.card_number)
  if (number) parts.push(`#${number}`)
  return parts.join(' · ')
}

function normalizeMatchText(value: string | null | undefined): string {
  return (value ?? '').trim().toLowerCase().replace(/\s+/g, ' ')
}

function yearsMatch(
  cardYear: number,
  contextYear: string | null | undefined,
): boolean {
  if (isPlaceholderYear(cardYear) || !contextYear) return false
  const ctx = contextYear.trim()
  if (!ctx) return false
  if (String(cardYear) === ctx) return true
  // Season strings like 2025-26 should match catalog year 2025.
  const prefix = ctx.split(/[-/]/)[0]?.trim()
  return Boolean(prefix && String(cardYear) === prefix)
}

function setNamesMatch(
  cardSetName: string,
  context: SetBackedAddContext,
): boolean {
  const card = normalizeMatchText(cardSetName)
  if (!card || isPlaceholderText(cardSetName)) return false

  const candidates = [
    context.setDisplayName,
    context.releaseName,
    context.setName,
  ]
    .map(normalizeMatchText)
    .filter(Boolean)

  return candidates.some(
    (candidate) =>
      card === candidate ||
      card.includes(candidate) ||
      candidate.includes(card),
  )
}

function playerNamesMatch(a: string, b: string): boolean {
  const left = normalizeMatchText(a)
  const right = normalizeMatchText(b)
  if (!left || !right) return false
  return left === right || left.includes(right) || right.includes(left)
}

/** Optional release id on catalog payloads (may be absent today). */
function cardReleaseId(card: CatalogCard): string | null {
  return blankToNull(card.provider_release_id ?? null)
}

export function matchesCurrentSet(
  card: CatalogCard,
  context: SetBackedAddContext | null,
): boolean {
  if (!context) return false
  if (card.match_source === 'release') return true
  const releaseId = cardReleaseId(card)
  if (
    context.providerReleaseId &&
    releaseId &&
    releaseId.toLowerCase() === context.providerReleaseId.toLowerCase()
  ) {
    return true
  }
  return yearsMatch(card.year, context.year) && setNamesMatch(card.set_name, context)
}

export function rankCatalogResults(
  results: CatalogCard[],
  context: SetBackedAddContext | null,
  filters: Pick<CatalogSearchInput, 'playerName' | 'cardNumber'> = {
    playerName: '',
    cardNumber: '',
  },
): RankedCatalogCard[] {
  const wantedNumber = normalizeCardNumber(filters.cardNumber)
  const wantedPlayer = filters.playerName.trim()

  const ranked = results.map((card) => {
    const releaseId = cardReleaseId(card)
    const exactRelease = Boolean(
      context?.providerReleaseId &&
        releaseId &&
        releaseId.toLowerCase() === context.providerReleaseId.toLowerCase(),
    )
    const yearSet =
      Boolean(context) &&
      yearsMatch(card.year, context?.year) &&
      setNamesMatch(card.set_name, context as SetBackedAddContext)
    const exactNumber =
      Boolean(wantedNumber) &&
      normalizeCardNumber(card.card_number) === wantedNumber
    const playerNumber =
      Boolean(wantedPlayer) &&
      Boolean(wantedNumber) &&
      playerNamesMatch(card.player_name, wantedPlayer) &&
      exactNumber

    let tier: CatalogMatchTier = 'broader'
    let score = 0

    if (exactRelease) {
      tier = 'release'
      score = 1000
    } else if (card.match_source === 'release') {
      tier = 'release'
      score = 950
    } else if (yearSet) {
      tier = 'year_set'
      score = 800
    } else if (playerNumber) {
      tier = 'player_number'
      score = 400
    } else {
      tier = 'broader'
      score = 0
    }

    if (yearSet && exactNumber) score += 250
    else if (exactNumber) score += 80

    if (wantedPlayer && playerNamesMatch(card.player_name, wantedPlayer)) {
      score += 40
    }

    if (matchesCurrentSet(card, context)) score += 10

    return {
      card,
      tier,
      score,
      matchesCurrentSet: matchesCurrentSet(card, context),
      exactCardNumber: exactNumber,
      primaryActionLabel: ADD_CARD_ACTION_LABEL,
    } satisfies RankedCatalogCard
  })

  return ranked.sort((a, b) => {
    if (b.score !== a.score) return b.score - a.score
    return a.card.player_name.localeCompare(b.card.player_name)
  })
}

export function partitionRankedResults(ranked: RankedCatalogCard[]): {
  currentSet: RankedCatalogCard[]
  other: RankedCatalogCard[]
} {
  return {
    currentSet: ranked.filter((item) => item.matchesCurrentSet),
    other: ranked.filter((item) => !item.matchesCurrentSet),
  }
}

export function isReleaseMatch(card: CatalogCard): boolean {
  return card.match_source === 'release' || Boolean(card.provider_release_id)
}

export function mergeCatalogSearchResults(
  releaseResults: CatalogCard[],
  broadResults: CatalogCard[],
): CatalogCard[] {
  const seen = new Set<string>()
  const merged: CatalogCard[] = []

  for (const card of [...releaseResults, ...broadResults]) {
    const key = (
      card.checklist_entry_id
        ? `checklist:${card.checklist_entry_id}`
        : `${card.provider}:${card.provider_card_id}`
    ).toLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    merged.push(card)
  }
  return merged
}

export function releaseSearchEligible(input: CatalogSearchInput): boolean {
  return (
    input.playerName.trim().length >= 2 || input.cardNumber.trim().length >= 1
  )
}

function blankToNull(value: string | null | undefined): string | null {
  if (value == null) return null
  const trimmed = value.trim()
  return trimmed || null
}
