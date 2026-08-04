import { Link } from 'react-router-dom'
import type { CardSightUsage } from '../types/cardsightUsage'
import { usageProgressPercent } from '../types/cardsightUsage'
import { formatDate } from '../utils/format'

interface CardSightUsageWidgetProps {
  usage: CardSightUsage | null
  loading?: boolean
  error?: string | null
}

export function CardSightUsageWidget({
  usage,
  loading,
  error,
}: CardSightUsageWidgetProps) {
  if (loading) {
    return (
      <section className="usage-widget" aria-label="CardSight usage">
        <p className="muted">Loading CardSight usage…</p>
      </section>
    )
  }

  if (error || !usage) {
    return (
      <section className="usage-widget" aria-label="CardSight usage">
        <div className="usage-widget__header">
          <h2 className="usage-widget__title">CardSight usage</h2>
          <Link to="/usage" className="text-link">
            Details
          </Link>
        </div>
        <p className="muted">{error ?? 'Usage unavailable.'}</p>
      </section>
    )
  }

  const pct = usageProgressPercent(usage)

  return (
    <section className="usage-widget" aria-label="CardSight usage">
      <Link to="/usage" className="usage-widget__hit">
        <div className="usage-widget__header">
          <h2 className="usage-widget__title">CardSight usage</h2>
          <span className="usage-widget__cta">Details</span>
        </div>
        <div className="usage-widget__stats">
          <div>
            <span className="usage-widget__label">Monthly budget</span>
            <span className="usage-widget__value">{usage.monthly_budget}</span>
          </div>
          <div>
            <span className="usage-widget__label">Used this month</span>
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
        <p className="usage-widget__reset muted">
          Last reset {formatDate(usage.period_start)} · next {formatDate(usage.reset_at)}
        </p>
      </Link>
    </section>
  )
}
