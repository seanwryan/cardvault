/** Shared query normalization for cache keys and submit dedupe. */

export function normalizeSearchQuery(query: string): string {
  return query
    .trim()
    .toLowerCase()
    .replace(/[#]+/g, ' ')
    .replace(/[^\w\s\-./]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

export function normalizeCardNumber(value: string): string {
  return value.trim().toLowerCase().replace(/^#+/, '').replace(/\s+/g, '')
}

/** Stable key for player + card number submissions. */
export function catalogSubmitCacheKey(input: {
  playerName?: string
  cardNumber?: string
  freeText?: string
  releaseId?: string | null
}): string {
  const player = normalizeSearchQuery(
    input.playerName?.trim() || input.freeText || '',
  )
  const number = normalizeCardNumber(input.cardNumber || '')
  const release = (input.releaseId || '').trim().toLowerCase()
  return `${release}|${player}|${number}`
}
