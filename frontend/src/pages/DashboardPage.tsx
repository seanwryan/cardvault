import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { listAllCards } from '../api/cards'
import { getProgressOverview, listCollections } from '../api/collections'
import { ApiError } from '../api/client'
import { ErrorState } from '../components/ErrorState'
import { LoadingState } from '../components/LoadingState'
import { PageHeader } from '../components/PageHeader'
import type { Card } from '../types/card'
import type { Collection } from '../types/collection'
import type { ProgressOverview } from '../types/collectionProgress'
import { compactSetProgressLabel } from '../utils/collectionProgress'
import { computeDashboardStats } from '../utils/dashboard'
import { formatDate } from '../utils/format'

export function DashboardPage() {
  const [cards, setCards] = useState<Card[] | null>(null)
  const [collections, setCollections] = useState<Collection[]>([])
  const [overview, setOverview] = useState<ProgressOverview | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  async function loadDashboard() {
    setLoading(true)
    setError(null)
    try {
      const [cardData, collectionData, progressData] = await Promise.all([
        listAllCards(),
        listCollections(),
        getProgressOverview().catch(() => null),
      ])
      setCards(cardData)
      setCollections(collectionData)
      setOverview(progressData)
    } catch (err) {
      const message =
        err instanceof ApiError
          ? err.message
          : 'Unable to load your collection.'
      setError(message)
      setCards(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadDashboard()
  }, [])

  if (loading) {
    return <LoadingState message="Loading…" />
  }

  if (error) {
    return (
      <ErrorState
        title="Unable to load"
        message={error}
        onRetry={() => void loadDashboard()}
      />
    )
  }

  const stats = computeDashboardStats(cards ?? [], collections)
  const inProgress = overview?.sets_in_progress ?? []

  return (
    <div className="page">
      <PageHeader
        title="Home"
        description="Upload a checklist, add cards, track progress."
        actions={
          <Link to="/cards/new" className="button button--primary">
            Add Card
          </Link>
        }
      />

      <section className="summary-strip" aria-label="Collection summary">
        <div className="summary-strip__item">
          <span className="summary-strip__label">Cards</span>
          <span className="summary-strip__value">{stats.uniqueCards}</span>
        </div>
        <div className="summary-strip__item">
          <span className="summary-strip__label">Collections</span>
          <span className="summary-strip__value">{stats.collectionCount}</span>
        </div>
        {inProgress.length > 0 ? (
          <div className="summary-strip__item">
            <span className="summary-strip__label">In progress</span>
            <span className="summary-strip__value">{inProgress.length}</span>
          </div>
        ) : null}
      </section>

      <div className="dashboard-lists">
        <section className="list-section" aria-labelledby="recent-heading">
          <div className="list-section__header">
            <h2 id="recent-heading">Recently added</h2>
            <Link to="/cards">View all</Link>
          </div>
          {stats.recentCards.length === 0 ? (
            <p className="list-section__empty">No cards yet.</p>
          ) : (
            <ul className="quiet-list">
              {stats.recentCards.map((card) => (
                <li key={card.id}>
                  <Link to={`/cards/${card.id}`} className="quiet-list__item">
                    <span className="quiet-list__title">{card.player_name}</span>
                    <span className="quiet-list__meta">
                      {card.year} · {card.set_name} #{card.card_number}
                    </span>
                    <span className="quiet-list__aside">
                      {formatDate(card.created_at)}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="list-section" aria-labelledby="progress-heading">
          <div className="list-section__header">
            <h2 id="progress-heading">Progress</h2>
            <Link to="/collections">Collections</Link>
          </div>
          {inProgress.length === 0 ? (
            <p className="list-section__empty">
              {overview?.tracked_sets?.length
                ? 'All tracked sets are complete.'
                : 'Upload a checklist to start tracking completion.'}
            </p>
          ) : (
            <ul className="quiet-list">
              {inProgress.slice(0, 6).map((set) => (
                <li key={set.collection_id}>
                  <Link
                    to={`/collections/${set.collection_id}`}
                    className="quiet-list__item"
                  >
                    <span className="quiet-list__title">{set.display_name}</span>
                    <span className="quiet-list__meta">
                      {compactSetProgressLabel(set, 'full')}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  )
}
