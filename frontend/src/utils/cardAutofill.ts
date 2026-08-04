import type { CatalogCard } from '../types/catalog'
import type { Sport } from '../types/card'
import type { SetBackedAddContext } from './catalogAddSearch'

export const VAGUE_SET_NAMES = new Set([
  'base set',
  'base',
  'main set',
  'main',
  'unknown',
  'n/a',
  'na',
  'none',
  'checklist',
  'base checklist',
])

export type AutofillField =
  | 'sport'
  | 'player_name'
  | 'year'
  | 'manufacturer'
  | 'set_name'
  | 'subset'
  | 'card_number'
  | 'team'
  | 'parallel'
  | 'image_url'
  | 'collection_id'
  | 'rookie_card'
  | 'autograph'
  | 'memorabilia'
  | 'catalog_provider'
  | 'catalog_card_id'
  | 'checklist_entry_id'

export interface AutofillFormSlice {
  sport: Sport
  player_name: string
  year: string
  manufacturer: string
  set_name: string
  subset: string
  card_number: string
  team: string
  parallel: string
  image_url: string
  collection_id: string
  rookie_card: boolean
  autograph: boolean
  memorabilia: boolean
  catalog_provider: string
  catalog_card_id: string
  checklist_entry_id: string
}

export function isVagueText(value: string | null | undefined): boolean {
  const trimmed = (value ?? '').trim()
  if (!trimmed) return true
  const lower = trimmed.toLowerCase()
  if (lower === 'unknown' || lower === 'n/a' || lower === 'na') return true
  if (lower === '0' || trimmed === '—' || trimmed === '-' || trimmed === '–') {
    return true
  }
  return VAGUE_SET_NAMES.has(lower)
}

export function isVagueYear(value: string | number | null | undefined): boolean {
  if (value == null) return true
  if (typeof value === 'number') return value === 0
  const trimmed = value.trim()
  if (!trimmed || trimmed === '0') return true
  return false
}

export function isHighConfidenceProviderText(
  value: string | null | undefined,
): boolean {
  return !isVagueText(value)
}

export function isHighConfidenceProviderYear(
  value: string | number | null | undefined,
): boolean {
  return !isVagueYear(value)
}

/** Higher is more specific: season (2025-26) > bare year (2025). */
export function yearSpecificity(value: string | number | null | undefined): number {
  if (isVagueYear(value)) return 0
  const text = String(value).trim()
  if (/^\d{4}\s*[-/]\s*\d{2,4}$/.test(text)) return 2
  if (/^\d{4}$/.test(text)) return 1
  return 1
}

export function yearStart(value: string | number | null | undefined): string | null {
  if (isVagueYear(value)) return null
  const text = String(value).trim()
  const match = text.match(/^(\d{4})/)
  return match ? match[1] : null
}

export function yearsCompatible(
  a: string | number | null | undefined,
  b: string | number | null | undefined,
): boolean {
  const left = yearStart(a)
  const right = yearStart(b)
  if (!left || !right) return false
  return left === right
}

function coerceYearString(value: string | number | null | undefined): string {
  if (typeof value === 'number') {
    return value === 0 ? '' : String(value)
  }
  const text = (value ?? '').trim()
  if (!text || text === '0') return ''
  return text
}

/**
 * Prefer linked season strings like 2025-26 over bare provider years.
 * Only replace linked year when provider is equally/more specific and compatible.
 */
export function preferLinkedYear(
  providerYear: string | number | null | undefined,
  linkedYear: string | null | undefined,
): string {
  const linked = (linkedYear ?? '').trim()
  const provider = coerceYearString(providerYear)

  if (!linked) return provider
  if (!provider) return linked

  if (!yearsCompatible(linked, provider)) {
    return linked
  }

  const linkedSpec = yearSpecificity(linked)
  const providerSpec = yearSpecificity(provider)
  if (providerSpec >= linkedSpec) return provider
  return linked
}

/** Resolve provider year using year_label when present (season strings). */
export function resolveProviderYear(
  card: Pick<CatalogCard, 'year' | 'year_label'>,
): string | number {
  const label = (card.year_label ?? '').trim()
  if (label) return label
  return card.year
}

export function linkedSetMainName(context: SetBackedAddContext | null): string {
  if (!context) return ''
  return (
    context.releaseName ||
    context.setDisplayName ||
    context.setName ||
    ''
  ).trim()
}

export function linkedManufacturer(context: SetBackedAddContext | null): string {
  if (!context) return ''
  return (context.manufacturer || context.brand || '').trim()
}

/**
 * Map provider set_name into main set vs subset given linked release context.
 * Vague names like "Base Set" never become the main set when a linked release exists.
 */
export function mapSetAndSubset(
  providerSetName: string | null | undefined,
  context: SetBackedAddContext | null,
): { set_name: string; subset: string } {
  const provider = (providerSetName ?? '').trim()
  const linkedMain = linkedSetMainName(context)

  if (linkedMain) {
    if (!provider || isVagueText(provider)) {
      return { set_name: linkedMain, subset: '' }
    }
    const providerNorm = provider.toLowerCase()
    const linkedNorm = linkedMain.toLowerCase()
    if (
      providerNorm === linkedNorm ||
      linkedNorm.includes(providerNorm) ||
      providerNorm.includes(linkedNorm)
    ) {
      return { set_name: linkedMain, subset: '' }
    }
    return { set_name: linkedMain, subset: provider }
  }

  if (!provider || isVagueText(provider)) {
    return { set_name: '', subset: '' }
  }
  return { set_name: provider, subset: '' }
}

function pickString(options: {
  provider?: string | null
  linked?: string | null
  current?: string | null
  dirty?: boolean
  allowVagueProvider?: boolean
}): string {
  if (options.dirty) return (options.current ?? '').trim()

  const provider = (options.provider ?? '').trim()
  if (provider && (options.allowVagueProvider || !isVagueText(provider))) {
    return provider
  }

  const linked = (options.linked ?? '').trim()
  if (linked && !isVagueText(linked)) return linked

  const current = (options.current ?? '').trim()
  if (current) return current

  return ''
}

/** Build identity prefills from linked set before any catalog selection. */
export function prefillFromLinkedSet(
  current: AutofillFormSlice,
  context: SetBackedAddContext | null,
  dirtyFields: ReadonlySet<string>,
): AutofillFormSlice {
  if (!context) return current

  const sport =
    dirtyFields.has('sport')
      ? current.sport
      : ((context.sport === 'baseball' || context.sport === 'basketball'
          ? context.sport
          : current.sport) as Sport)

  return {
    ...current,
    sport,
    year: dirtyFields.has('year')
      ? current.year
      : preferLinkedYear(null, context.year) || current.year,
    manufacturer: dirtyFields.has('manufacturer')
      ? current.manufacturer
      : linkedManufacturer(context) || current.manufacturer,
    set_name: dirtyFields.has('set_name')
      ? current.set_name
      : linkedSetMainName(context) || current.set_name,
    collection_id: dirtyFields.has('collection_id')
      ? current.collection_id
      : context.collectionId || current.collection_id,
  }
}

/**
 * Apply catalog match with precedence:
 * specific provider → linked CardSet → current (non-dirty) → blank.
 * Never overwrite dirty user edits.
 */
export function applyCatalogAutofill(
  current: AutofillFormSlice,
  card: CatalogCard,
  context: SetBackedAddContext | null,
  dirtyFields: ReadonlySet<string>,
): AutofillFormSlice {
  const mapped = mapSetAndSubset(card.set_name, context)
  const year = dirtyFields.has('year')
    ? current.year
    : preferLinkedYear(resolveProviderYear(card), context?.year) || current.year

  const manufacturer = dirtyFields.has('manufacturer')
    ? current.manufacturer
    : pickString({
        provider: card.manufacturer,
        linked: linkedManufacturer(context),
        current: current.manufacturer,
      })

  const setName = dirtyFields.has('set_name')
    ? current.set_name
    : mapped.set_name || current.set_name

  const subset = dirtyFields.has('subset')
    ? current.subset
    : pickString({
        provider: card.subset_name || card.subset,
        current: mapped.subset || current.subset,
        allowVagueProvider: false,
      }) ||
      mapped.subset ||
      current.subset

  const player = dirtyFields.has('player_name')
    ? current.player_name
    : pickString({
        provider: card.player_name,
        current: current.player_name,
        allowVagueProvider: false,
      })

  const providerNumber =
    card.card_number_available === false || isVagueText(card.card_number)
      ? ''
      : card.card_number

  const cardNumber = dirtyFields.has('card_number')
    ? current.card_number
    : pickString({
        provider: providerNumber,
        current: current.card_number,
      })

  const team = dirtyFields.has('team')
    ? current.team
    : pickString({
        provider: card.team,
        current: current.team,
      })

  const parallel = dirtyFields.has('parallel')
    ? current.parallel
    : pickString({
        provider: card.parallel,
        current: current.parallel,
      })

  const imageUrl = dirtyFields.has('image_url')
    ? current.image_url
    : pickString({
        provider: card.image_url,
        current: current.image_url,
        allowVagueProvider: true,
      })

  const sport = dirtyFields.has('sport')
    ? current.sport
    : context?.sport === 'baseball' || context?.sport === 'basketball'
      ? context.sport
      : card.sport || current.sport

  return {
    ...current,
    sport,
    player_name: player,
    year,
    manufacturer,
    set_name: setName,
    subset,
    card_number: cardNumber,
    team,
    parallel,
    image_url: imageUrl,
    collection_id: dirtyFields.has('collection_id')
      ? current.collection_id
      : context?.collectionId || current.collection_id,
    rookie_card: dirtyFields.has('rookie_card')
      ? current.rookie_card
      : card.rookie_card,
    autograph: dirtyFields.has('autograph')
      ? current.autograph
      : card.autograph,
    memorabilia: dirtyFields.has('memorabilia')
      ? current.memorabilia
      : card.memorabilia,
    catalog_provider: card.provider,
    catalog_card_id: card.provider_card_id,
    checklist_entry_id: dirtyFields.has('checklist_entry_id')
      ? current.checklist_entry_id
      : card.checklist_entry_id || current.checklist_entry_id || '',
  }
}

/** Parse form year / season into an integer for API submit. */
export function parseYearForSubmit(value: string): number | null {
  const trimmed = value.trim()
  if (!trimmed) return null
  if (/^\d{4}$/.test(trimmed)) {
    const year = Number(trimmed)
    return year >= 1800 && year <= 2100 ? year : null
  }
  const match = trimmed.match(/^(\d{4})\s*[-/]/)
  if (!match) return null
  const year = Number(match[1])
  return year >= 1800 && year <= 2100 ? year : null
}

export function catalogResultHasImage(imageUrl: string | null | undefined): boolean {
  const trimmed = (imageUrl ?? '').trim()
  return Boolean(trimmed) && !isVagueText(trimmed)
}
