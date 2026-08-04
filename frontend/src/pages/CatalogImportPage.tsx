import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  getCatalogCsvSchema,
  importCatalogCsv,
  validateCatalogImport,
} from '../api/catalog'
import { ApiError } from '../api/client'
import { PageHeader } from '../components/PageHeader'
import { StatusMessage } from '../components/StatusMessage'
import type { CatalogCsvSchema, CatalogImportSummary } from '../types/catalogImport'

type Step = 'choose' | 'validated' | 'imported'

export function CatalogImportPage() {
  const navigate = useNavigate()
  const [file, setFile] = useState<File | null>(null)
  const [schema, setSchema] = useState<CatalogCsvSchema | null>(null)
  const [step, setStep] = useState<Step>('choose')
  const [summary, setSummary] = useState<CatalogImportSummary | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    void getCatalogCsvSchema()
      .then(setSchema)
      .catch(() => setSchema(null))
  }, [])

  async function handleValidate() {
    if (!file) {
      setError('Choose a CSV file first.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const result = await validateCatalogImport(file)
      setSummary(result)
      setStep('validated')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Validation failed.')
    } finally {
      setBusy(false)
    }
  }

  async function handleImport() {
    if (!file) return
    setBusy(true)
    setError(null)
    try {
      const result = await importCatalogCsv(file)
      setSummary(result)
      setStep('imported')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Import failed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="page">
      <PageHeader
        title="Import Checklist"
        description="Validate a CSV checklist, review errors, then explicitly confirm the import."
        actions={
          <Link to="/catalog" className="button button--ghost">
            Back to catalog
          </Link>
        }
      />

      {error ? <StatusMessage tone="error" message={error} /> : null}

      <section className="panel">
        <h2>Expected CSV format</h2>
        {schema ? (
          <>
            <p className="muted">{schema.notes}</p>
            <p>
              <strong>Required:</strong> {schema.required.join(', ')}
            </p>
            <details>
              <summary>All columns</summary>
              <code className="csv-columns">{schema.columns.join(', ')}</code>
            </details>
          </>
        ) : (
          <p className="muted">Loading schema…</p>
        )}
        <p className="muted" style={{ marginTop: '0.75rem' }}>
          Development sample:{' '}
          <code>backend/data/catalog_examples/2025-26_topps_nba_hoops_sample.csv</code>
        </p>
      </section>

      <section className="panel import-steps">
        <h2>Step 1 — Choose file</h2>
        <label className="field">
          <span>CSV checklist</span>
          <input
            type="file"
            accept=".csv,text/csv"
            onChange={(event) => {
              const next = event.target.files?.[0] ?? null
              setFile(next)
              setSummary(null)
              setStep('choose')
            }}
          />
        </label>
        {file ? <p className="muted">Selected: {file.name}</p> : null}

        <div className="form-actions" style={{ justifyContent: 'flex-start' }}>
          <button
            type="button"
            className="button button--secondary"
            onClick={() => void handleValidate()}
            disabled={!file || busy}
          >
            {busy && step === 'choose' ? 'Validating…' : 'Step 2 — Validate'}
          </button>
        </div>
      </section>

      {summary && (step === 'validated' || step === 'imported') ? (
        <section className="panel">
          <h2>{step === 'imported' ? 'Step 5 — Import summary' : 'Step 3 — Validation results'}</h2>
          <div className="stat-grid" style={{ marginBottom: '1rem' }}>
            <article className="stat">
              <p className="stat__label">Valid</p>
              <p className="stat__value">{summary.valid}</p>
            </article>
            <article className="stat">
              <p className="stat__label">Invalid</p>
              <p className="stat__value">{summary.invalid}</p>
            </article>
            <article className="stat">
              <p className="stat__label">Duplicates</p>
              <p className="stat__value">{summary.duplicate}</p>
            </article>
            <article className="stat">
              <p className="stat__label">
                {step === 'imported' ? 'Inserted' : 'Would insert'}
              </p>
              <p className="stat__value">
                {step === 'imported' ? summary.inserted : summary.valid}
              </p>
            </article>
          </div>

          {summary.errors.length > 0 ? (
            <div className="import-errors">
              <h3>Row-level messages</h3>
              <ul>
                {summary.errors.slice(0, 50).map((item, index) => (
                  <li key={`${item.row_number}-${index}`}>
                    <strong>Row {item.row_number}:</strong> {item.message}
                  </li>
                ))}
              </ul>
              {summary.errors.length > 50 ? (
                <p className="muted">Showing first 50 of {summary.errors.length} messages.</p>
              ) : null}
            </div>
          ) : (
            <p className="muted">No row-level errors.</p>
          )}

          {step === 'validated' ? (
            <div className="form-actions" style={{ justifyContent: 'flex-start' }}>
              <button
                type="button"
                className="button button--primary"
                onClick={() => void handleImport()}
                disabled={busy || summary.valid === 0}
              >
                {busy ? 'Importing…' : 'Step 4 — Confirm import'}
              </button>
            </div>
          ) : (
            <>
              {summary.integration_run_id ? (
                <p className="muted" style={{ marginBottom: '0.85rem' }}>
                  Integration run:{' '}
                  <Link to={`/integrations/runs/${summary.integration_run_id}`}>
                    {summary.integration_run_id}
                  </Link>
                </p>
              ) : null}
              <div className="form-actions" style={{ justifyContent: 'flex-start' }}>
                <button
                  type="button"
                  className="button button--primary"
                  onClick={() => navigate('/catalog')}
                >
                  View imported sets
                </button>
                <Link to="/cards/new" className="button button--ghost">
                  Try Search Catalog
                </Link>
              </div>
            </>
          )}
        </section>
      ) : null}
    </div>
  )
}
