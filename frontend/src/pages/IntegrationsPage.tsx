import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  getCardSightUsage,
  getIntegrationSummary,
  listIntegrationRuns,
} from '../api/integrations'
import { ApiError } from '../api/client'
import { EmptyState } from '../components/EmptyState'
import { ErrorState } from '../components/ErrorState'
import { LoadingState } from '../components/LoadingState'
import { PageHeader } from '../components/PageHeader'
import type { CardSightUsage } from '../types/cardsightUsage'
import type { IntegrationRun, IntegrationSummary } from '../types/integration'
import { formatDate, titleCase } from '../utils/format'

function statusClass(status: string): string {
  const normalized = status.toLowerCase()
  if (normalized.includes('fail')) return 'status-badge--failed'
  if (normalized.includes('warn')) return 'status-badge--warning'
  if (normalized.includes('success') || normalized === 'completed') {
    return 'status-badge--success'
  }
  return 'status-badge--neutral'
}

export function IntegrationsPage() {
  const [summary, setSummary] = useState<IntegrationSummary | null>(null)
  const [usage, setUsage] = useState<CardSightUsage | null>(null)
  const [runs, setRuns] = useState<IntegrationRun[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  async function load() {
    setLoading(true)
    setError(null)
    try {
      const [summaryData, runsData, usageData] = await Promise.all([
        getIntegrationSummary(),
        listIntegrationRuns({ limit: 50, offset: 0 }),
        getCardSightUsage().catch(() => null),
      ])
      setSummary(summaryData)
      setRuns(runsData.items)
      setTotal(runsData.total)
      setUsage(usageData)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to load integrations. Is the API running?',
      )
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [])

  if (loading) return <LoadingState message="Loading integrations…" />
  if (error) {
    return (
      <ErrorState title="Integrations unavailable" message={error} onRetry={() => void load()} />
    )
  }

  return (
    <div className="page">
      <PageHeader
        title="Integrations"
        description="Local run history for catalog imports, exports, and other providers."
      />

      {usage ? (
        <section className="quiet-section" aria-label="Card database usage">
          <div className="quiet-section__header">
            <h2 className="quiet-section__title">
              CardSight usage
              <span className={`usage-card__status status-badge ${statusClass(usage.status)}`}>
                {usage.status}
              </span>
            </h2>
            <Link to="/usage" className="text-link">
              View details
            </Link>
          </div>
          <p className="muted">
            {usage.calls_used} used · {usage.calls_remaining} remaining of{' '}
            {usage.monthly_budget} · resets {formatDate(usage.reset_at)}
          </p>
          {!usage.configured ? (
            <p className="muted">External card database is not configured.</p>
          ) : null}
        </section>
      ) : null}

      {summary ? (
        <section className="stat-grid" aria-label="Integration summary">
          <article className="stat">
            <p className="stat__label">Recent runs</p>
            <p className="stat__value">{summary.total_recent_runs}</p>
          </article>
          <article className="stat">
            <p className="stat__label">Successful</p>
            <p className="stat__value">{summary.successful}</p>
          </article>
          <article className="stat">
            <p className="stat__label">With warnings</p>
            <p className="stat__value">{summary.completed_with_warnings}</p>
          </article>
          <article className="stat">
            <p className="stat__label">Failed</p>
            <p className="stat__value">{summary.failed}</p>
          </article>
        </section>
      ) : null}

      {runs.length === 0 ? (
        <EmptyState
          title="No integration runs yet"
          description="Imports and CSV exports will appear here once they run."
        />
      ) : (
        <section className="panel">
          <div className="panel__header">
            <h2>Recent runs</h2>
            <span className="muted">{total} total</span>
          </div>
          <div className="table-wrap">
            <table className="data-table integration-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Type</th>
                  <th>Direction</th>
                  <th>Status</th>
                  <th>Started</th>
                  <th>Counts</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr key={run.id}>
                    <td>
                      <Link to={`/integrations/runs/${run.id}`} className="table-link">
                        {run.integration_name}
                      </Link>
                      <p className="muted integration-table__sub">
                        {run.source_system} → {run.target_system}
                      </p>
                    </td>
                    <td>{run.integration_type}</td>
                    <td>{titleCase(run.direction)}</td>
                    <td>
                      <span className={`status-badge ${statusClass(run.status)}`}>
                        {run.status.replaceAll('_', ' ')}
                      </span>
                    </td>
                    <td>{formatDate(run.started_at)}</td>
                    <td className="integration-table__counts">
                      <span title="Created">{run.created_count}c</span>
                      <span title="Updated">{run.updated_count}u</span>
                      <span title="Skipped">{run.skipped_count}s</span>
                      <span title="Warnings">{run.warning_count}w</span>
                      <span title="Failed">{run.failed_count}f</span>
                    </td>
                    <td>
                      <Link
                        to={`/integrations/runs/${run.id}`}
                        className="button button--ghost button--small"
                      >
                        View
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  )
}
