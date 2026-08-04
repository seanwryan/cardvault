import { apiRequest } from './client'
import type { CardSightUsage } from '../types/cardsightUsage'
import type {
  IntegrationRunDetail,
  IntegrationRunItemListParams,
  IntegrationRunItemListResponse,
  IntegrationRunListParams,
  IntegrationRunListResponse,
  IntegrationSummary,
} from '../types/integration'

function buildQuery(
  params: Record<string, string | number | undefined | null>,
): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue
    search.set(key, String(value))
  }
  const query = search.toString()
  return query ? `?${query}` : ''
}

export async function getCardSightUsage(options?: {
  recentLimit?: number
}): Promise<CardSightUsage> {
  return apiRequest<CardSightUsage>(
    `/api/integrations/cardsight/usage${buildQuery({
      recent_limit: options?.recentLimit,
    })}`,
  )
}

export async function getIntegrationSummary(): Promise<IntegrationSummary> {
  return apiRequest<IntegrationSummary>('/api/integrations/summary')
}

export async function listIntegrationRuns(
  params: IntegrationRunListParams = {},
): Promise<IntegrationRunListResponse> {
  return apiRequest<IntegrationRunListResponse>(
    `/api/integrations/runs${buildQuery({
      integration_type: params.integration_type,
      status: params.status,
      direction: params.direction,
      source_system: params.source_system,
      date_from: params.date_from,
      date_to: params.date_to,
      limit: params.limit,
      offset: params.offset,
    })}`,
  )
}

export async function getIntegrationRun(runId: string): Promise<IntegrationRunDetail> {
  return apiRequest<IntegrationRunDetail>(`/api/integrations/runs/${runId}`)
}

export async function listIntegrationRunItems(
  runId: string,
  params: IntegrationRunItemListParams = {},
): Promise<IntegrationRunItemListResponse> {
  return apiRequest<IntegrationRunItemListResponse>(
    `/api/integrations/runs/${runId}/items${buildQuery({
      status: params.status,
      limit: params.limit,
      offset: params.offset,
    })}`,
  )
}
