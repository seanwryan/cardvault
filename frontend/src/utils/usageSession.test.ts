import { describe, expect, it, beforeEach } from 'vitest'
import {
  readUsageSession,
  recordSessionCardAdded,
  sessionStatsFromCalls,
  writeUsageSession,
} from './usageSession'

describe('usageSession', () => {
  beforeEach(() => {
    sessionStorage.clear()
  })

  it('creates and increments session card counts', () => {
    const first = readUsageSession()
    expect(first.cardsAdded).toBe(0)
    expect(first.startedAt).toBeTruthy()
    recordSessionCardAdded()
    recordSessionCardAdded(2)
    expect(readUsageSession().cardsAdded).toBe(3)
  })

  it('counts session API activity after startedAt', () => {
    writeUsageSession({
      startedAt: '2026-07-30T12:00:00.000Z',
      cardsAdded: 1,
    })
    const stats = sessionStatsFromCalls(
      [
        {
          occurred_at: '2026-07-30T11:00:00.000Z',
          counted_against_budget: true,
          cache_hit: false,
          api_calls: 1,
        },
        {
          occurred_at: '2026-07-30T12:30:00.000Z',
          counted_against_budget: true,
          cache_hit: false,
          api_calls: 1,
        },
        {
          occurred_at: '2026-07-30T13:00:00.000Z',
          counted_against_budget: false,
          cache_hit: true,
          api_calls: 0,
        },
      ],
      '2026-07-30T12:00:00.000Z',
    )
    expect(stats.apiCallsUsed).toBe(1)
    expect(stats.cacheHits).toBe(1)
  })
})
