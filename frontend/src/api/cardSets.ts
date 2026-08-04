import { apiRequest } from './client'
import type {
  CardSetSearchResponse,
  CardSetUpdatePayload,
  CardSetEnrichmentResult,
} from '../types/cardSet'
import type { CatalogCard } from '../types/catalog'
import type { CardSetSummary } from '../types/collection'

function buildSearchQuery(q: string, limit?: number): string {
  const params = new URLSearchParams({ q })
  if (limit !== undefined) params.set('limit', String(limit))
  return params.toString()
}

/** Local CardVault CardSet registry only — never calls CardSight. */
export async function searchLocalCardSets(
  q: string,
  limit = 20,
): Promise<CardSetSearchResponse> {
  return apiRequest<CardSetSearchResponse>(
    `/api/card-sets/search?${buildSearchQuery(q, limit)}`,
  )
}

/** Explicit CardSight provider search — call only on user action. */
export async function searchCardSightCardSets(
  q: string,
  limit = 20,
): Promise<CardSetSearchResponse> {
  return apiRequest<CardSetSearchResponse>(
    `/api/card-sets/providers/cardsight/search?${buildSearchQuery(q, limit)}`,
  )
}

export async function getCardSet(cardSetId: string): Promise<CardSetSummary> {
  return apiRequest<CardSetSummary>(`/api/card-sets/${encodeURIComponent(cardSetId)}`)
}

export async function updateCardSet(
  cardSetId: string,
  payload: CardSetUpdatePayload,
): Promise<CardSetSummary> {
  return apiRequest<CardSetSummary>(`/api/card-sets/${encodeURIComponent(cardSetId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
}

export async function enrichCardSet(
  cardSetId: string,
  options: { force?: boolean } = {},
): Promise<CardSetEnrichmentResult> {
  const params = new URLSearchParams()
  if (options.force) params.set('force', 'true')
  const query = params.toString()
  return apiRequest<CardSetEnrichmentResult>(
    `/api/card-sets/${encodeURIComponent(cardSetId)}/enrich${query ? `?${query}` : ''}`,
    { method: 'POST' },
  )
}

export async function searchCardSetCards(
  cardSetId: string,
  options: { player?: string; cardNumber?: string; limit?: number } = {},
): Promise<{
  results: CatalogCard[]
  count: number
  cached: boolean
  external_call_made: boolean
  warning: string | null
  release_id: string
  source?: string | null
}> {
  const params = new URLSearchParams()
  if (options.player) params.set('player', options.player)
  if (options.cardNumber) params.set('card_number', options.cardNumber)
  if (options.limit !== undefined) params.set('limit', String(options.limit))
  const query = params.toString()
  return apiRequest(
    `/api/card-sets/${encodeURIComponent(cardSetId)}/cards/search${
      query ? `?${query}` : ''
    }`,
  )
}

export async function previewChecklistImport(cardSetId: string): Promise<{
  card_set_id: string
  provider_release_id: string
  estimated_card_count: number | null
  estimated_pages: number
  page_size: number
  budget_remaining: number | null
  already_imported: boolean
  existing_card_count: number | null
  warning: string | null
  external_call_made: boolean
}> {
  return apiRequest(
    `/api/card-sets/${encodeURIComponent(cardSetId)}/checklist/preview`,
  )
}

export async function importChecklist(
  cardSetId: string,
): Promise<{
  card_set_id: string
  catalog_set_id: string
  cards_imported: number
  cards_skipped: number
  pages_fetched: number
  total_reported: number | null
  checklist_imported_at: string | null
  checklist_last_refreshed_at: string | null
  external_call_made: boolean
}> {
  return apiRequest(
    `/api/card-sets/${encodeURIComponent(cardSetId)}/checklist/import?confirm=true`,
    { method: 'POST' },
  )
}

export async function previewChecklistFile(
  cardSetId: string,
  file: File,
): Promise<import('../types/checklistFile').ChecklistFilePreview> {
  const body = new FormData()
  body.append('file', file)
  return apiRequest(
    `/api/card-sets/${encodeURIComponent(cardSetId)}/checklist-file/preview`,
    { method: 'POST', body },
  )
}

export async function previewChecklistFileSheet(
  cardSetId: string,
  payload: {
    import_token: string
    sheet_name: string
    header_row: number
  },
): Promise<import('../types/checklistFile').ChecklistFileSheetPreview> {
  return apiRequest(
    `/api/card-sets/${encodeURIComponent(cardSetId)}/checklist-file/sheet-preview`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  )
}

export async function dryRunChecklistFileImport(
  cardSetId: string,
  payload: Record<string, unknown>,
): Promise<import('../types/checklistFile').ChecklistFileDryRun> {
  return apiRequest(
    `/api/card-sets/${encodeURIComponent(cardSetId)}/checklist-file/import`,
    {
      method: 'POST',
      body: JSON.stringify({ ...payload, dry_run: true }),
    },
  )
}

export async function importChecklistFile(
  cardSetId: string,
  payload: Record<string, unknown>,
): Promise<import('../types/checklistFile').ChecklistFileImportResult> {
  return apiRequest(
    `/api/card-sets/${encodeURIComponent(cardSetId)}/checklist-file/import`,
    {
      method: 'POST',
      body: JSON.stringify({ ...payload, dry_run: false }),
    },
  )
}

export interface ChecklistReanalysisResult {
  card_set_id: string
  catalog_set_id?: string | null
  message: string
  unchanged: number
  changed: number
  rookie_labels_added: number
  autograph_labels_confirmed: number
  memorabilia_labels_added: number
  numbered_labels_added: number
  links_before: number
  links_after: number
  links_broken: number
  rows_require_review: number
  summary_lines: string[]
}

export async function reanalyzeChecklist(
  cardSetId: string,
): Promise<ChecklistReanalysisResult> {
  return apiRequest(
    `/api/card-sets/${encodeURIComponent(cardSetId)}/checklist/reanalyze`,
    { method: 'POST' },
  )
}

export async function listEntryVariants(
  cardSetId: string,
  checklistEntryId: string,
): Promise<import('../types/parallelDefinition').ChecklistVariantListResponse> {
  return apiRequest(
    `/api/card-sets/${encodeURIComponent(cardSetId)}/checklist-entries/${encodeURIComponent(checklistEntryId)}/variants`,
  )
}

/** Combined set import preview — multipart FormData (do not set Content-Type). */
export async function previewCombinedImport(
  cardSetId: string,
  options: {
    checklistFile: File
    masterListFile?: File | null
    masterListText?: string
    importToken?: string | null
    smartImport?: boolean
  },
): Promise<import('../types/parallelDefinition').CombinedImportPreview> {
  const endpoint = `/api/card-sets/${encodeURIComponent(cardSetId)}/imports/combined/preview`
  const form = new FormData()
  form.append('checklist_file', options.checklistFile)
  if (options.masterListFile) {
    form.append('master_list_file', options.masterListFile)
  } else if (options.masterListText?.trim()) {
    form.append('master_list_text', options.masterListText.trim())
  }
  if (options.importToken) {
    form.append('import_token', options.importToken)
  }
  if (options.smartImport != null) {
    form.append('smart_import', String(options.smartImport))
  }

  try {
    return await apiRequest(endpoint, { method: 'POST', body: form })
  } catch (err) {
    if (err instanceof Error && !(err as { status?: number }).status) {
      console.error('[combined preview] network error', { endpoint })
    } else {
      const apiErr = err as { status?: number; message?: string; detail?: unknown }
      console.error('[combined preview] failed', {
        endpoint,
        status: apiErr.status,
        detail: apiErr.detail ?? apiErr.message,
      })
    }
    throw err
  }
}

/** Confirm combined import — multipart FormData. */
export async function confirmCombinedImport(
  cardSetId: string,
  options: {
    checklistFile?: File | null
    masterListFile?: File | null
    masterListText?: string | null
    importToken?: string | null
    smartImport?: boolean
    sourceLabel?: string | null
  },
): Promise<{
  checklist: import('../types/checklistFile').ChecklistFileImportResult
  master_list: Record<string, unknown>
  status: string
  warnings: string[]
}> {
  const form = new FormData()
  if (options.checklistFile) {
    form.append('checklist_file', options.checklistFile)
  }
  if (options.importToken) {
    form.append('import_token', options.importToken)
  }
  if (options.masterListFile) {
    form.append('master_list_file', options.masterListFile)
  } else if (options.masterListText?.trim()) {
    form.append('master_list_text', options.masterListText.trim())
  }
  if (options.smartImport != null) {
    form.append('smart_import', String(options.smartImport))
  }
  if (options.sourceLabel) {
    form.append('source_label', options.sourceLabel)
  }
  return apiRequest(
    `/api/card-sets/${encodeURIComponent(cardSetId)}/imports/combined?confirm=true`,
    { method: 'POST', body: form },
  )
}

/** @deprecated Prefer listEntryVariants / checklist-groups */
export async function listParallelDefinitions(
  cardSetId: string,
): Promise<import('../types/parallelDefinition').ParallelDefinitionListResponse> {
  return apiRequest(
    `/api/card-sets/${encodeURIComponent(cardSetId)}/parallel-definitions`,
  )
}
