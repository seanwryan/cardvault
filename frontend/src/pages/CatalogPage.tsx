import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { getCardSightStatus, listCatalogSets } from '../api/catalog'
import { ApiError } from '../api/client'
import { EmptyState } from '../components/EmptyState'
import { ErrorState } from '../components/ErrorState'
import { LoadingState } from '../components/LoadingState'
import { PageHeader } from '../components/PageHeader'
import { SportBadge } from '../components/SportBadge'
import { StatusMessage } from '../components/StatusMessage'
import type { Sport } from '../types/card'
import type { CardSightStatus } from '../types/catalog'
import type { CatalogSet } from '../types/catalogImport'

export function CatalogPage() {
  const [sets, setSets] = useState<CatalogSet[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [sport, setSport] = useState<Sport | ''>('')
  const [season, setSeason] = useState('')
  const [cardsightStatus, setCardsightStatus] = useState<CardSightStatus | null>(null)
  const [cardsightStatusError, setCardsightStatusError] = useState<string | null>(null)

  async function load() {
    setLoading(true)
    setError(null)
    try {
      const data = await listCatalogSets({
        sport: sport || undefined,
        season: season.trim() || undefined,
      })
      setSets(data)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load catalog sets.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [sport, season])

  useEffect(() => {
    void getCardSightStatus()
      .then((status) => {
        setCardsightStatus(status)
        setCardsightStatusError(null)
      })
      .catch((err) => {
        setCardsightStatus(null)
        setCardsightStatusError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load CardSight status.',
        )
      })
  }, [])

  const totalCards = useMemo(
    () => sets.reduce((sum, item) => sum + item.card_count, 0),
    [sets],
  )

  if (loading) return <LoadingState message="Loading catalog…" />
  if (error) {
    return (
      <ErrorState title="Catalog unavailable" message={error} onRetry={() => void load()} />
    )
  }

  return (
    <div className="page">
      <PageHeader
        title="Catalog"
        description="Imported checklists available for searching."
        actions={
          <Link to="/catalog/import" className="button button--primary">
            Import checklist
          </Link>
        }
      />

      <details className="quiet-details">
        <summary>Online lookup status</summary>
        <section className="panel integration-status" aria-label="Online lookup status">
          {cardsightStatusError ? (
            <StatusMessage tone="info" message={cardsightStatusError} />
          ) : null}
          {cardsightStatus ? (
            <dl className="integration-status__grid">
              <div>
                <dt>Configured</dt>
                <dd>{cardsightStatus.configured ? 'Yes' : 'No'}</dd>
              </div>
              <div>
                <dt>Lookups used</dt>
                <dd>{cardsightStatus.local_calls_used}</dd>
              </div>
              <div>
                <dt>Lookups remaining</dt>
                <dd>{cardsightStatus.local_calls_remaining}</dd>
              </div>
              <div>
                <dt>Monthly budget</dt>
                <dd>{cardsightStatus.local_monthly_budget}</dd>
              </div>
            </dl>
          ) : null}
        </section>
      </details>

      <section className="filters filters--four" aria-label="Catalog filters">
        <label className="field">
          <span>Sport</span>
          <select
            value={sport}
            onChange={(event) => setSport(event.target.value as Sport | '')}
          >
            <option value="">All sports</option>
            <option value="baseball">Baseball</option>
            <option value="basketball">Basketball</option>
          </select>
        </label>
        <label className="field">
          <span>Season</span>
          <input
            type="search"
            value={season}
            onChange={(event) => setSeason(event.target.value)}
            placeholder="e.g. 2025-26"
          />
        </label>
        <div className="field">
          <span>Summary</span>
          <p className="muted" style={{ paddingTop: '0.7rem' }}>
            {sets.length} set{sets.length === 1 ? '' : 's'} · {totalCards} cards
          </p>
        </div>
      </section>

      {sets.length === 0 ? (
        <EmptyState
          title="No imported checklists yet"
          description="Import a CSV checklist to make search more complete for your cards."
          action={
            <Link to="/catalog/import" className="button button--primary">
              Import Checklist
            </Link>
          }
        />
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Product</th>
                <th>Sport</th>
                <th>Season</th>
                <th>Manufacturer</th>
                <th>Cards</th>
                <th>Source</th>
              </tr>
            </thead>
            <tbody>
              {sets.map((item) => (
                <tr key={item.id}>
                  <td>
                    <Link to={`/catalog/sets/${item.id}`} className="table-link">
                      {item.product_name}
                    </Link>
                    {item.release_name ? (
                      <p className="muted">{item.release_name}</p>
                    ) : null}
                  </td>
                  <td>
                    <SportBadge sport={item.sport} />
                  </td>
                  <td>{item.season}</td>
                  <td>{item.manufacturer}</td>
                  <td>{item.card_count}</td>
                  <td>{item.source_name}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
