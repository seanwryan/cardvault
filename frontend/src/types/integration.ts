export interface IntegrationRun {
  id: string
  definition_id: string | null
  integration_name: string
  integration_type: string
  direction: string
  source_system: string
  target_system: string
  status: string
  started_at: string
  completed_at: string | null
  duration_seconds: number | null
  received_count: number
  created_count: number
  updated_count: number
  skipped_count: number
  warning_count: number
  failed_count: number
  error_summary: string | null
}

export interface IntegrationRunItem {
  id: string
  run_id: string
  source_identifier: string | null
  row_number: number | null
  status: string
  action: string | null
  error_code: string | null
  error_message: string | null
  warning_message: string | null
  created_at: string
}

export interface IntegrationRunDetail extends IntegrationRun {
  recent_issues: IntegrationRunItem[]
}

export interface IntegrationRunListResponse {
  items: IntegrationRun[]
  total: number
  limit: number
  offset: number
}

export interface IntegrationRunItemListResponse {
  items: IntegrationRunItem[]
  total: number
  limit: number
  offset: number
}

export interface IntegrationSummary {
  total_recent_runs: number
  successful: number
  completed_with_warnings: number
  failed: number
}

export interface IntegrationRunListParams {
  integration_type?: string
  status?: string
  direction?: string
  source_system?: string
  date_from?: string
  date_to?: string
  limit?: number
  offset?: number
}

export interface IntegrationRunItemListParams {
  status?: string
  limit?: number
  offset?: number
}
