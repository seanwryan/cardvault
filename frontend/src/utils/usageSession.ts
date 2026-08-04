const SESSION_KEY = 'cardvault.usageSession.v1'

export interface UsageSession {
  startedAt: string
  cardsAdded: number
}

function nowIso(): string {
  return new Date().toISOString()
}

export function readUsageSession(): UsageSession {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY)
    if (raw) {
      const parsed = JSON.parse(raw) as UsageSession
      if (parsed?.startedAt) {
        return {
          startedAt: parsed.startedAt,
          cardsAdded: Number(parsed.cardsAdded) || 0,
        }
      }
    }
  } catch {
    // ignore
  }
  const session: UsageSession = { startedAt: nowIso(), cardsAdded: 0 }
  writeUsageSession(session)
  return session
}

export function writeUsageSession(session: UsageSession): void {
  try {
    sessionStorage.setItem(SESSION_KEY, JSON.stringify(session))
  } catch {
    // ignore
  }
}

export function ensureUsageSession(): UsageSession {
  return readUsageSession()
}

export function recordSessionCardAdded(count = 1): UsageSession {
  const session = readUsageSession()
  const next = {
    ...session,
    cardsAdded: session.cardsAdded + count,
  }
  writeUsageSession(next)
  return next
}

export function sessionStatsFromCalls(
  calls: Array<{
    occurred_at: string
    counted_against_budget: boolean
    cache_hit: boolean
    api_calls?: number
  }>,
  startedAt: string,
): { apiCallsUsed: number; cacheHits: number } {
  const start = new Date(startedAt).getTime()
  let apiCallsUsed = 0
  let cacheHits = 0
  for (const call of calls) {
    const at = new Date(call.occurred_at).getTime()
    if (Number.isNaN(at) || at < start) continue
    if (call.cache_hit) cacheHits += 1
    if (typeof call.api_calls === 'number') {
      apiCallsUsed += call.api_calls
    } else if (call.counted_against_budget) {
      apiCallsUsed += 1
    }
  }
  return { apiCallsUsed, cacheHits }
}
