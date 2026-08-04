export type CardSightUsageStatus = 'normal' | 'low' | 'critical' | 'exhausted'

export interface CardSightRecentCall {
  operation: string
  bucket: string
  occurred_at: string
  success: boolean
  cache_hit: boolean
  counted_against_budget: boolean
  error_code: string | null
  request_fingerprint: string | null
  api_calls?: number
  activity_label?: string
}

export interface CardSightUsageBreakdown {
  cache_hits: number
  external_searches: number
  metadata_refreshes: number
  checklist_imports: number
  pricing_refreshes: number
}

export interface CardSightUsage {
  provider: string
  configured: boolean
  monthly_budget: number
  calls_used: number
  calls_remaining: number
  period_start: string
  reset_at: string
  reset_period: string
  cache_hits: number
  outbound_calls: Record<string, number>
  breakdown?: CardSightUsageBreakdown
  recent_calls: CardSightRecentCall[]
  status: CardSightUsageStatus | string
}

export function usageProgressPercent(usage: Pick<CardSightUsage, 'calls_used' | 'monthly_budget'>): number {
  if (usage.monthly_budget <= 0) return 0
  return Math.max(0, Math.min(100, (usage.calls_used / usage.monthly_budget) * 100))
}
