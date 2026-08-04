import { useEffect, useMemo, useState } from 'react'
import {
  confirmCombinedImport,
  previewChecklistFile,
  previewChecklistFileSheet,
  previewCombinedImport,
} from '../api/cardSets'
import { ApiError } from '../api/client'
import type {
  ChecklistColumnMapping,
  ChecklistFileImportResult,
  ChecklistFilePreview,
} from '../types/checklistFile'
import type { CombinedImportPreview } from '../types/parallelDefinition'
import {
  CHECKLIST_TARGET_FIELDS,
  detectedSetTitle,
  mappingIsValid,
} from '../types/checklistFile'

type WizardStep =
  | 'checklist'
  | 'master-list'
  | 'combined-review'
  | 'sheet'
  | 'mapping'
  | 'done'

interface ChecklistFileImportWizardProps {
  open: boolean
  cardSetId: string
  alreadyImported: boolean
  busy?: boolean
  onClose: () => void
  onImported: (result: ChecklistFileImportResult) => void
}

const CHECKLIST_ACCEPTED = '.xlsx,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv'
const MASTER_LIST_ACCEPTED = '.txt,text/plain'

const PRIMARY_STEPS = [
  { id: 'checklist', label: 'Upload Checklist' },
  { id: 'master-list', label: 'Upload Master Card List' },
  { id: 'analyze', label: 'Analyze' },
  { id: 'combined-review', label: 'Review Matches' },
  { id: 'import', label: 'Import Set' },
] as const

function primaryStepIndex(step: WizardStep, analyzing: boolean): number {
  if (step === 'checklist' || step === 'sheet' || step === 'mapping') {
    return 0
  }
  if (step === 'master-list') return analyzing ? 2 : 1
  if (step === 'combined-review') return 3
  if (step === 'done') return 4
  return 0
}

export function ChecklistFileImportWizard({
  open,
  cardSetId,
  alreadyImported,
  onClose,
  onImported,
}: ChecklistFileImportWizardProps) {
  const [step, setStep] = useState<WizardStep>('checklist')
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [analyzing, setAnalyzing] = useState(false)
  const [preview, setPreview] = useState<ChecklistFilePreview | null>(null)
  const [checklistFile, setChecklistFile] = useState<File | null>(null)
  const [masterListFile, setMasterListFile] = useState<File | null>(null)
  const [masterListText, setMasterListText] = useState('')
  const [sheetName, setSheetName] = useState('')
  const [headerRow, setHeaderRow] = useState(0)
  const [columns, setColumns] = useState<string[]>([])
  const [mapping, setMapping] = useState<ChecklistColumnMapping>({})
  const [sampleRows, setSampleRows] = useState<Array<Record<string, string | null>>>([])
  const [importMode, setImportMode] = useState<'replace' | 'merge'>(
    alreadyImported ? 'merge' : 'replace',
  )
  const [sourceLabel, setSourceLabel] = useState('')
  const [result, setResult] = useState<ChecklistFileImportResult | null>(null)
  const [useSmart, setUseSmart] = useState(true)
  const [importToken, setImportToken] = useState<string | null>(null)
  const [combinedPreview, setCombinedPreview] = useState<CombinedImportPreview | null>(
    null,
  )

  useEffect(() => {
    if (!open) return
    setStep('checklist')
    setError(null)
    setStatus(null)
    setBusy(false)
    setAnalyzing(false)
    setPreview(null)
    setChecklistFile(null)
    setMasterListFile(null)
    setMasterListText('')
    setSheetName('')
    setHeaderRow(0)
    setColumns([])
    setMapping({})
    setSampleRows([])
    setImportMode(alreadyImported ? 'merge' : 'replace')
    setSourceLabel('')
    setResult(null)
    setUseSmart(true)
    setImportToken(null)
    setCombinedPreview(null)
  }, [open, alreadyImported])

  const analysis = preview?.analysis ?? null
  const mappedPreviewRows = useMemo(() => {
    return sampleRows.slice(0, 6).map((row) => ({
      card_number: mapping.card_number ? row[mapping.card_number] : null,
      player_name: mapping.player_name ? row[mapping.player_name] : null,
      team: mapping.team ? row[mapping.team] : null,
      subset: mapping.subset ? row[mapping.subset] : null,
      parallel: mapping.parallel ? row[mapping.parallel] : null,
    }))
  }, [sampleRows, mapping])

  if (!open) return null

  async function handleChecklistFile(file: File | null) {
    if (!file) return
    setBusy(true)
    setError(null)
    setStatus(null)
    try {
      // Keep the original File for Analyze Both Sources FormData.
      setChecklistFile(file)
      const data = await previewChecklistFile(cardSetId, file)
      setPreview(data)
      setImportToken(data.import_token)
      setSheetName(data.analysis?.canonical_sheet || data.selected_sheet)
      setHeaderRow(data.detected_header_row)
      setColumns(data.detected_columns)
      setMapping(data.suggested_column_mapping)
      setSampleRows(data.sample_rows)
      const confidence = data.analysis?.confidence
      if (confidence === 'low') {
        setUseSmart(false)
        setStep('sheet')
      } else {
        setUseSmart(true)
        setStep('master-list')
      }
    } catch (err) {
      setChecklistFile(null)
      setError(err instanceof ApiError ? err.message : 'Unable to read that checklist file.')
    } finally {
      setBusy(false)
    }
  }

  async function refreshSheet(nextSheet: string, nextHeader: number) {
    if (!preview) return
    setBusy(true)
    setError(null)
    try {
      const data = await previewChecklistFileSheet(cardSetId, {
        import_token: preview.import_token,
        sheet_name: nextSheet,
        header_row: nextHeader,
      })
      setSheetName(data.sheet_name)
      setHeaderRow(data.header_row)
      setColumns(data.detected_columns)
      setMapping(data.suggested_column_mapping)
      setSampleRows(data.sample_rows)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to preview that sheet.')
    } finally {
      setBusy(false)
    }
  }

  function updateMapping(field: string, source: string) {
    setMapping((current) => {
      const next: ChecklistColumnMapping = { ...current }
      if (source) {
        for (const key of Object.keys(next)) {
          if (next[key] === source) next[key] = null
        }
      }
      next[field] = source || null
      return next
    })
  }

  async function confirmImport(smart: boolean) {
    if (!checklistFile && !importToken) {
      setError('Checklist file is missing. Upload the checklist again.')
      setStep('checklist')
      return
    }
    setBusy(true)
    setError(null)
    setStatus('Importing set…')
    try {
      const data = await confirmCombinedImport(cardSetId, {
        checklistFile,
        masterListFile,
        masterListText: masterListText.trim() || null,
        importToken,
        smartImport: smart,
        sourceLabel: sourceLabel || null,
      })
      setResult(data.checklist)
      setError(null)
      setStatus(data.status || 'Imported')
      setStep('done')
      onImported(data.checklist)
    } catch (err) {
      const message =
        err instanceof ApiError
          ? err.status === 0
            ? err.message
            : `Import failed\n\n${err.message}`
          : 'Import failed.'
      setError(message)
      setStatus(null)
    } finally {
      setBusy(false)
    }
  }

  async function analyzeBothSources(skip = false) {
    if (!checklistFile) {
      setError('Checklist file is missing. Upload the checklist again.')
      setStep('checklist')
      return
    }
    if (busy || analyzing) return

    const nextMasterFile = skip ? null : masterListFile
    const nextMasterText = skip ? '' : masterListText.trim()
    if (skip) {
      setMasterListFile(null)
      setMasterListText('')
    }

    const hasMaster = Boolean(nextMasterFile) || Boolean(nextMasterText)
    if (!skip && !hasMaster) {
      setError(
        'Upload a master card list file or paste the text, or choose Skip master list.',
      )
      return
    }

    setBusy(true)
    setAnalyzing(true)
    setError(null)
    setStatus(
      hasMaster
        ? 'Analyzing checklist and master list...'
        : 'Analyzing checklist...',
    )
    try {
      const data = await previewCombinedImport(cardSetId, {
        checklistFile,
        masterListFile: nextMasterFile,
        masterListText: nextMasterText || undefined,
        importToken,
        smartImport: useSmart,
      })
      if (data.import_token) {
        setImportToken(data.import_token)
      }
      setCombinedPreview(data)
      setError(null)
      setStatus(data.status || 'Analysis complete')
      setStep('combined-review')
    } catch (err) {
      const message =
        err instanceof ApiError
          ? err.status === 0
            ? err.message
            : `Analysis failed\n\n${err.message}`
          : 'Analysis failed.'
      setError(message)
      setStatus(null)
    } finally {
      setBusy(false)
      setAnalyzing(false)
    }
  }

  function handleMasterFile(file: File | null) {
    if (!file) return
    setMasterListFile(file)
    setMasterListText('')
    setError(null)
    setStatus(null)
  }

  const title = detectedSetTitle(analysis, preview?.file_name)
  const activePrimary = primaryStepIndex(step, analyzing)
  const hasMasterInput = Boolean(masterListFile) || Boolean(masterListText.trim())

  return (
    <div className="dialog-backdrop" role="presentation" onClick={onClose}>
      <div
        className="dialog dialog--wide checklist-file-wizard"
        role="dialog"
        aria-modal="true"
        aria-label="Import checklist and master list"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="dialog__header">
          <h2>Import Set</h2>
          <button type="button" className="button button--ghost" onClick={onClose}>
            Close
          </button>
        </div>

        {step !== 'done' ? (
          <nav className="wizard-steps" aria-label="Import steps">
            <ol className="wizard-steps__list">
              {PRIMARY_STEPS.map((item, index) => (
                <li
                  key={item.id}
                  className={
                    index === activePrimary
                      ? 'wizard-steps__item wizard-steps__item--active'
                      : index < activePrimary
                        ? 'wizard-steps__item wizard-steps__item--done'
                        : 'wizard-steps__item'
                  }
                >
                  <span className="wizard-steps__index">{index + 1}</span>
                  <span className="wizard-steps__label">{item.label}</span>
                </li>
              ))}
            </ol>
          </nav>
        ) : null}

        {status ? (
          <p className="wizard-status" role="status">
            {status}
          </p>
        ) : null}

        {error ? (
          <p className="inline-error" role="alert" style={{ whiteSpace: 'pre-wrap' }}>
            {error}
          </p>
        ) : null}

        {step === 'checklist' ? (
          <div className="wizard-panel">
            <h3>Upload Checklist</h3>
            <p>
              Provide the manufacturer checklist workbook. This is the canonical card
              list for the set.
            </p>
            <label className="file-drop">
              <span>
                {busy
                  ? 'Reading checklist…'
                  : 'Drag and drop or choose checklist (.xlsx)'}
              </span>
              <input
                type="file"
                accept={CHECKLIST_ACCEPTED}
                disabled={busy}
                aria-label="Upload checklist xlsx"
                onChange={(event) => {
                  void handleChecklistFile(event.target.files?.[0] ?? null)
                }}
              />
            </label>
            <p className="muted">
              Supported: .xlsx, .csv · Max 10 MB · Macros not allowed
            </p>
            <p className="muted">
              Next you will upload the Master Card List (.txt) for variants and serial
              limits.
            </p>
          </div>
        ) : null}

        {step === 'master-list' ? (
          <div className="wizard-panel">
            <h3>Upload Master Card List</h3>
            {preview || checklistFile ? (
              <div className="wizard-source-summary" role="status">
                <p>
                  <strong>Checklist ready:</strong>{' '}
                  {checklistFile?.name || preview?.file_name || 'Workbook'}
                  {title ? ` · ${title}` : ''}
                  {analysis?.unique_row_count != null
                    ? ` · ${analysis.unique_row_count} cards`
                    : ''}
                </p>
                <button
                  type="button"
                  className="text-link"
                  disabled={busy}
                  onClick={() => {
                    setPreview(null)
                    setChecklistFile(null)
                    setImportToken(null)
                    setStep('checklist')
                  }}
                >
                  Change checklist
                </button>
              </div>
            ) : null}
            <p>
              Adds group-specific variants, serial limits, and other product structure
              from the manufacturer master card list.
            </p>
            <label className="file-drop">
              <span>
                {masterListFile
                  ? masterListFile.name
                  : 'Drag and drop or choose master card list (.txt)'}
              </span>
              <input
                type="file"
                accept={MASTER_LIST_ACCEPTED}
                disabled={busy || analyzing}
                aria-label="Upload master card list txt"
                onChange={(event) => {
                  handleMasterFile(event.target.files?.[0] ?? null)
                }}
              />
            </label>
            <label className="field">
              <span>Or paste master list text</span>
              <textarea
                rows={12}
                value={masterListText}
                disabled={busy || analyzing}
                aria-label="Paste master card list text"
                placeholder={
                  'Base Set\n300 cards\n\nParallels\nRainbow\nRainbow Yellow /275\n…'
                }
                onChange={(event) => {
                  setMasterListText(event.target.value)
                  if (event.target.value.trim()) {
                    setMasterListFile(null)
                  }
                  setError(null)
                  setStatus(null)
                }}
              />
            </label>
            {alreadyImported ? (
              <fieldset className="import-mode">
                <legend>Checklist already exists</legend>
                <label>
                  <input
                    type="radio"
                    name="smart_mode"
                    checked={importMode === 'merge'}
                    onChange={() => setImportMode('merge')}
                  />
                  Update existing checklist
                </label>
                <label>
                  <input
                    type="radio"
                    name="smart_mode"
                    checked={importMode === 'replace'}
                    onChange={() => setImportMode('replace')}
                  />
                  Replace existing checklist
                </label>
              </fieldset>
            ) : null}
            <div className="dialog__actions">
              <button
                type="button"
                className="button button--ghost"
                disabled={busy || analyzing}
                onClick={() => setStep('checklist')}
              >
                Back
              </button>
              <button
                type="button"
                className="button button--ghost"
                disabled={busy || analyzing || !checklistFile}
                onClick={() => void analyzeBothSources(true)}
              >
                {analyzing ? 'Analyzing…' : 'Skip master list'}
              </button>
              <button
                type="button"
                className="button button--primary"
                disabled={busy || analyzing || !checklistFile || !hasMasterInput}
                onClick={() => void analyzeBothSources(false)}
              >
                {analyzing ? 'Analyzing…' : 'Analyze Both Sources'}
              </button>
            </div>
            <p className="muted">
              Skip only if you do not have a master card list. You can add variants later.
            </p>
          </div>
        ) : null}

        {step === 'combined-review' && combinedPreview ? (
          <div className="wizard-panel">
            <h3>Review Matches</h3>
            <p className="muted">
              Checklist and master list were analyzed together. Exact and high-confidence
              matches can be imported as-is; review items stay inspectable.
            </p>
            <ul className="import-metrics">
              <li>
                Checklist entries found:{' '}
                <strong>{combinedPreview.checklist_entries_found}</strong>
              </li>
              <li>
                Checklist groups found:{' '}
                <strong>{combinedPreview.checklist_groups_found}</strong>
              </li>
              <li>
                Master-list groups matched:{' '}
                <strong>{combinedPreview.master_list_groups_matched}</strong>
              </li>
              <li>
                Variant definitions found:{' '}
                <strong>{combinedPreview.variant_definitions_found}</strong>
              </li>
              <li>
                Groups needing review:{' '}
                <strong>{combinedPreview.groups_needing_review}</strong>
              </li>
            </ul>
            {(combinedPreview.auto_accepted_groups?.length ?? 0) > 0 ? (
              <div className="wizard-source-summary" role="status">
                <p>
                  <strong>Auto-accepted</strong> (exact/high confidence):{' '}
                  {combinedPreview.auto_accepted_groups!
                    .map((group) => group.master_group_name)
                    .join(', ')}
                </p>
              </div>
            ) : null}
            {combinedPreview.groups.length === 0 ? (
              <p className="muted">No group matches need review.</p>
            ) : (
              <div className="subset-progress__list">
                <p className="muted">Review these uncertain groups:</p>
                {combinedPreview.groups.map((group) => (
                  <details key={group.master_group_name} className="variant-group">
                    <summary>
                      <strong>{group.master_group_name}</strong>
                      {' · '}
                      {group.status}
                      {group.xlsx_group_name
                        ? ` → ${group.xlsx_group_name}`
                        : ''}
                      {' · '}
                      {group.variant_count} variants
                      {group.has_standard ? '' : ' · Standard version: No'}
                    </summary>
                    <p className="muted">
                      Category: {group.category}
                      {group.checklist_entries != null
                        ? ` · Checklist entries: ${group.checklist_entries}`
                        : ''}
                      {group.master_list_rows != null
                        ? ` · Master-list rows: ${group.master_list_rows}`
                        : ''}
                      {' · Confidence: '}
                      {group.confidence}
                    </p>
                    <ul>
                      {group.variants.slice(0, 12).map((variant) => (
                        <li key={variant.name}>
                          {variant.display_name || variant.name}
                        </li>
                      ))}
                    </ul>
                  </details>
                ))}
              </div>
            )}
            {(combinedPreview.ignored_line_count ?? 0) > 0 ? (
              <details className="wizard-diagnostics">
                <summary>
                  Ignored source lines: {combinedPreview.ignored_line_count}
                  {' · '}
                  View parser diagnostics
                </summary>
                <ul className="quiet-list">
                  {(combinedPreview.ignored_diagnostics || [])
                    .slice(0, 40)
                    .map((item) => (
                      <li key={`${item.line_number}-${item.classification}`}>
                        Line {item.line_number} —{' '}
                        {item.classification.replace(/_/g, ' ')}
                        {item.raw_line
                          ? `: ${item.raw_line.slice(0, 80)}`
                          : ''}
                      </li>
                    ))}
                </ul>
              </details>
            ) : null}
            {combinedPreview.warnings.length > 0 ? (
              <div className="inline-warning" role="status">
                {combinedPreview.warnings.slice(0, 5).map((warning) => (
                  <p key={warning}>{warning}</p>
                ))}
              </div>
            ) : null}
            <div className="dialog__actions">
              <button
                type="button"
                className="button button--ghost"
                disabled={busy}
                onClick={() => {
                  setError(null)
                  setStatus(null)
                  setStep('master-list')
                }}
              >
                Back
              </button>
              <button
                type="button"
                className="button button--primary"
                disabled={busy}
                onClick={() => void confirmImport(useSmart)}
              >
                {busy
                  ? 'Importing…'
                  : combinedPreview.groups_needing_review > 0
                    ? 'Import Set with review items'
                    : 'Import Set'}
              </button>
            </div>
          </div>
        ) : null}

        {step === 'sheet' && preview ? (
          <div className="wizard-panel">
            <p className="muted">Advanced: choose sheet and header row.</p>
            {preview.warnings.map((warning) => (
              <p key={warning} className="inline-warning" role="status">
                {warning}
              </p>
            ))}
            <label>
              Sheet
              <select
                value={sheetName}
                disabled={busy}
                onChange={(event) => {
                  void refreshSheet(event.target.value, headerRow)
                }}
              >
                {preview.sheet_names.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Header row (0-based)
              <input
                type="number"
                min={0}
                value={headerRow}
                disabled={busy}
                onChange={(event) => setHeaderRow(Number(event.target.value) || 0)}
                onBlur={() => void refreshSheet(sheetName, headerRow)}
              />
            </label>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    {columns.map((col) => (
                      <th key={col}>{col}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {sampleRows.slice(0, 5).map((row, index) => (
                    <tr key={index}>
                      {columns.map((col) => (
                        <td key={col}>{row[col] ?? ''}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="dialog__actions">
              <button
                type="button"
                className="button button--ghost"
                onClick={() => setStep('checklist')}
              >
                Back
              </button>
              <button
                type="button"
                className="button button--primary"
                disabled={busy}
                onClick={() => setStep('mapping')}
              >
                Continue to mapping
              </button>
            </div>
          </div>
        ) : null}

        {step === 'mapping' ? (
          <div className="wizard-panel">
            <p>Map file columns to CardVault fields. Card number or player is required.</p>
            <div className="mapping-grid">
              {CHECKLIST_TARGET_FIELDS.map((field) => (
                <label key={field.key}>
                  {field.label}
                  {field.recommended ? ' *' : ''}
                  <select
                    value={mapping[field.key] ?? ''}
                    onChange={(event) => updateMapping(field.key, event.target.value)}
                  >
                    <option value="">Ignore</option>
                    {columns.map((col) => (
                      <option key={col} value={col}>
                        {col}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
            </div>
            <h3>Live preview</h3>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Player</th>
                    <th>Team</th>
                    <th>Subset</th>
                    <th>Parallel</th>
                  </tr>
                </thead>
                <tbody>
                  {mappedPreviewRows.map((row, index) => (
                    <tr key={index}>
                      <td>{row.card_number}</td>
                      <td>{row.player_name}</td>
                      <td>{row.team}</td>
                      <td>{row.subset}</td>
                      <td>{row.parallel}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="dialog__actions">
              <button type="button" className="button button--ghost" onClick={() => setStep('sheet')}>
                Back
              </button>
              <button
                type="button"
                className="button button--primary"
                disabled={busy || !mappingIsValid(mapping)}
                onClick={() => {
                  setUseSmart(false)
                  setStep('master-list')
                }}
              >
                Continue to Master List
              </button>
            </div>
          </div>
        ) : null}

        {step === 'done' && result ? (
          <div className="wizard-panel">
            <p role="status">
              Imported {result.cards_imported} cards
              {result.cards_updated ? ` · updated ${result.cards_updated}` : ''}
              {result.cards_skipped ? ` · skipped ${result.cards_skipped}` : ''}.
            </p>
            <p className="muted">{result.checklist_card_count} checklist cards on this set.</p>
            <div className="dialog__actions">
              <button type="button" className="button button--primary" onClick={onClose}>
                View checklist
              </button>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  )
}
