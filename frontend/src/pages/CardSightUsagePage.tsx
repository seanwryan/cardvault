import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { getCardSightUsage } from '../api/integrations'
import { ApiError } from '../api/client'
import { ErrorState } from '../components/ErrorState'
import { LoadingState } from '../components/LoadingState'
import { PageHeader } from '../components/PageHeader'
import type { CardSightUsage } from '../types/cardsightUsage'
import { usageProgressPercent } from '../types/cardsightUsage'
import { formatDate } from '../utils/format'
import {
  ensureUsageSession,
  sessionStatsFromCalls,
} from '../utils/usageSession'

function formatDateTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(date)
}

function fallbackLabel(call: CardSightUsage['recent_calls'][number]): string {
  if (call.activity_label) return call.activity_label
  if (call.cache_hit) return '✓ Local search (0 API calls)'
  if (call.counted_against_budget) {
    if (call.operation.includes('enrich') || call.operation.includes('release_detail')) {
      return 'Refresh metadata (1 API call)'
    }
    return 'Search CardSight (1 API call)'
  }
  if (call.operation.includes('checklist_import')) return 'Import checklist (0 API calls)'
  if (call.operation.includes('checklist')) return 'Browse checklist (0 API calls)'
  return `${call.operation.replaceAll('_', ' ')} (0 API calls)`
}

export function CardSightUsagePage() {
  const [usage, setUsage] = useState<CardSightUsage | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const session = useMemo(() => ensureUsageSession(), [])

  async function load() {
    setLoading(true)
    setError(null)
    try {
      const data = await getCardSightUsage({ recentLimit: 75 })
      setUsage(data)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load CardSight usage.')
      setUsage(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [])

  if (loading) return <LoadingState message="Loading CardSight usage…" />
  if (error || !usage) {
    return (
      <ErrorState
        title="CardSight usage unavailable"
        message={error ?? 'Usage data not found.'}
        onRetry={() => void load()}
      />
    )
  }

  const breakdown = usage.breakdown ?? {
    cache_hits: usage.cache_hits,
    external_searches: usage.outbound_calls?.set_search ?? 0,
    metadata_refreshes: usage.outbound_calls?.set_enrichment ?? 0,
    checklist_imports: usage.outbound_calls?.checklist_import ?? 0,
    pricing_refreshes: usage.outbound_calls?.pricing ?? 0,
  }
  const pct = usageProgressPercent(usage)
  const sessionActivity = sessionStatsFromCalls(usage.recent_calls, session.startedAt)

  return (
    <div className="page">
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <Link to="/">Home</Link>
        <span className="breadcrumb__item">
          <span className="breadcrumb__sep">/</span>
          <span aria-current="page">CardSight usage</span>
        </span>
      </nav>

      <PageHeader
        title="CardSight usage"
        description="Local monthly budget tracking for CardSight calls. Keys are never shown."
      />

      {!usage.configured ? (
        <p className="muted">CardSight is not configured in this environment.</p>
      ) : null}

      <section className="quiet-section" aria-label="Monthly budget">
        <div className="quiet-section__header">
          <h2 className="quiet-section__title">This month</h2>
          <span className="muted">{usage.reset_period}</span>
        </div>
        <div className="usage-detail__stats">
          <div>
            <span className="usage-widget__label">Monthly budget</span>
            <span className="usage-widget__value">{usage.monthly_budget}</span>
          </div>
          <div>
            <span className="usage-widget__label">Used</span>
            <span className="usage-widget__value">{usage.calls_used}</span>
          </div>
          <div>
            <span className="usage-widget__label">Remaining</span>
            <span className="usage-widget__value">{usage.calls_remaining}</span>
          </div>
        </div>
        <div
          className="progress-bar usage-widget__bar"
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(pct)}
          aria-label="Monthly CardSight budget used"
        >
          <span className="progress-bar__fill" style={{ width: `${pct}%` }} />
        </div>
        <p className="muted">
          Last reset {formatDate(usage.period_start)} · resets {formatDate(usage.reset_at)}
        </p>
      </section>

      <section className="quiet-section" aria-label="Usage breakdown">
        <h2 className="quiet-section__title">Breakdown</h2>
        <dl className="detail-list">
          <div>
            <dt>Cache hits</dt>
            <dd>{breakdown.cache_hits}</dd>
          </div>
          <div>
            <dt>External searches</dt>
            <dd>{breakdown.external_searches}</dd>
          </div>
          <div>
            <dt>Metadata refreshes</dt>
            <dd>{breakdown.metadata_refreshes}</dd>
          </div>
          <div>
            <dt>Checklist imports</dt>
            <dd>{breakdown.checklist_imports}</dd>
          </div>
        </dl>
        <p className="muted">
          Checklist imports should normally stay at 0 when you use local XLSX/CSV files.
        </p>
      </section>

      <section className="quiet-section" aria-label="This session">
        <h2 className="quiet-section__title">This session</h2>
        <dl className="detail-list">
          <div>
            <dt>Cards added</dt>
            <dd>{session.cardsAdded}</dd>
          </div>
          <div>
            <dt>API calls used</dt>
            <dd>{sessionActivity.apiCallsUsed}</dd>
          </div>
          <div>
            <dt>Cache hits</dt>
            <dd>{sessionActivity.cacheHits}</dd>
          </div>
        </dl>
        <p className="muted">Session started {formatDateTime(session.startedAt)}.</p>
      </section>

      <section className="quiet-section" aria-label="Recent API activity">
        <div className="quiet-section__header">
          <h2 className="quiet-section__title">Recent activity</h2>
          <span className="muted">{usage.recent_calls.length} events</span>
        </div>
        {usage.recent_calls.length === 0 ? (
          <p className="muted">No CardSight activity this month.</p>
        ) : (
          <ul className="quiet-list">
            {usage.recent_calls.map((call, index) => (
              <li key={`${call.occurred_at}-${call.operation}-${index}`}>
                <div className="quiet-list__item">
                  <span className="quiet-list__title">{fallbackLabel(call)}</span>
                  <span className="quiet-list__meta">
                    {call.success ? 'ok' : call.error_code || 'failed'}
                    {call.cache_hit ? ' · cache' : ''}
                    {!call.success && call.error_code ? '' : ''}
                  </span>
                  <span className="quiet-list__aside">
                    {formatDateTime(call.occurred_at)}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
