import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  getIntegrationRun,
  listIntegrationRunItems,
} from '../api/integrations'
import { ApiError } from '../api/client'
import { EmptyState } from '../components/EmptyState'
import { ErrorState } from '../components/ErrorState'
import { LoadingState } from '../components/LoadingState'
import { PageHeader } from '../components/PageHeader'
import type {
  IntegrationRunDetail,
  IntegrationRunItem,
} from '../types/integration'
import { formatDate, titleCase } from '../utils/format'

function statusClass(status: string): string {
  const normalized = status.toLowerCase()
  if (normalized.includes('fail') || normalized.includes('error')) {
    return 'status-badge--failed'
  }
  if (normalized.includes('warn')) return 'status-badge--warning'
  if (normalized.includes('success') || normalized === 'completed') {
    return 'status-badge--success'
  }
  return 'status-badge--neutral'
}

export function IntegrationRunDetailPage() {
  const { runId } = useParams<{ runId: string }>()
  const [run, setRun] = useState<IntegrationRunDetail | null>(null)
  const [items, setItems] = useState<IntegrationRunItem[]>([])
  const [itemsTotal, setItemsTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  async function load() {
    if (!runId) {
      setError('Missing run id.')
      setLoading(false)
      return
    }

    setLoading(true)
    setError(null)
    try {
      const [detail, itemPage] = await Promise.all([
        getIntegrationRun(runId),
        listIntegrationRunItems(runId, { limit: 100, offset: 0 }),
      ])
      setRun(detail)
      setItems(itemPage.items)
      setItemsTotal(itemPage.total)
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setError('That integration run was not found.')
      } else if (err instanceof ApiError) {
        setError(err.message)
      } else {
        setError('Unable to load this integration run.')
      }
      setRun(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [runId])

  if (loading) return <LoadingState message="Loading run…" />
  if (error || !run) {
    return (
      <ErrorState
        title="Run unavailable"
        message={error ?? 'Run not found.'}
        onRetry={() => void load()}
      />
    )
  }

  const issues =
    run.recent_issues.length > 0
      ? run.recent_issues
      : items.filter((item) => {
          const status = item.status.toLowerCase()
          return (
            status.includes('fail') ||
            status.includes('error') ||
            status.includes('warn') ||
            Boolean(item.error_message) ||
            Boolean(item.warning_message)
          )
        })

  return (
    <div className="page">
      <PageHeader
        title={run.integration_name}
        description={`${run.integration_type} · ${titleCase(run.direction)} · ${run.source_system} → ${run.target_system}`}
        actions={
          <Link to="/integrations" className="button button--ghost">
            Back to integrations
          </Link>
        }
      />

      <div className="detail-hero">
        <span className={`status-badge ${statusClass(run.status)}`}>
          {run.status.replaceAll('_', ' ')}
        </span>
        <span className="muted">Started {formatDate(run.started_at)}</span>
        {run.completed_at ? (
          <span className="muted">Completed {formatDate(run.completed_at)}</span>
        ) : null}
        {run.duration_seconds != null ? (
          <span className="muted">{run.duration_seconds.toFixed(1)}s</span>
        ) : null}
      </div>

      <section className="stat-grid" aria-label="Run counts">
        <article className="stat">
          <p className="stat__label">Received</p>
          <p className="stat__value">{run.received_count}</p>
        </article>
        <article className="stat">
          <p className="stat__label">Created</p>
          <p className="stat__value">{run.created_count}</p>
        </article>
        <article className="stat">
          <p className="stat__label">Updated</p>
          <p className="stat__value">{run.updated_count}</p>
        </article>
        <article className="stat">
          <p className="stat__label">Skipped</p>
          <p className="stat__value">{run.skipped_count}</p>
        </article>
        <article className="stat">
          <p className="stat__label">Warnings</p>
          <p className="stat__value">{run.warning_count}</p>
        </article>
        <article className="stat">
          <p className="stat__label">Failed</p>
          <p className="stat__value">{run.failed_count}</p>
        </article>
      </section>

      {run.error_summary ? (
        <p className="inline-error" role="alert">
          {run.error_summary}
        </p>
      ) : null}

      <section className="panel">
        <div className="panel__header">
          <h2>Issues</h2>
          <span className="muted">{issues.length} shown</span>
        </div>
        {issues.length === 0 ? (
          <EmptyState
            title="No issues recorded"
            description="This run completed without row-level warnings or failures."
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table integration-table">
              <thead>
                <tr>
                  <th>Row</th>
                  <th>Status</th>
                  <th>Action</th>
                  <th>Message</th>
                  <th>Source</th>
                </tr>
              </thead>
              <tbody>
                {issues.map((item) => (
                  <tr key={item.id}>
                    <td>{item.row_number ?? '—'}</td>
                    <td>
                      <span className={`status-badge ${statusClass(item.status)}`}>
                        {item.status.replaceAll('_', ' ')}
                      </span>
                    </td>
                    <td>{item.action ?? '—'}</td>
                    <td>
                      {item.error_message || item.warning_message || '—'}
                      {item.error_code ? (
                        <span className="muted"> ({item.error_code})</span>
                      ) : null}
                    </td>
                    <td>{item.source_identifier ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel">
        <div className="panel__header">
          <h2>All items</h2>
          <span className="muted">{itemsTotal} total</span>
        </div>
        {items.length === 0 ? (
          <p className="panel__empty">No item rows were recorded for this run.</p>
        ) : (
          <div className="table-wrap">
            <table className="data-table integration-table">
              <thead>
                <tr>
                  <th>Row</th>
                  <th>Status</th>
                  <th>Action</th>
                  <th>Created</th>
                  <th>Source</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id}>
                    <td>{item.row_number ?? '—'}</td>
                    <td>
                      <span className={`status-badge ${statusClass(item.status)}`}>
                        {item.status.replaceAll('_', ' ')}
                      </span>
                    </td>
                    <td>{item.action ?? '—'}</td>
                    <td>{formatDate(item.created_at)}</td>
                    <td>{item.source_identifier ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
