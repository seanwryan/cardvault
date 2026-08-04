import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { getCatalogSet, listCatalogSetCards } from '../api/catalog'
import { ApiError } from '../api/client'
import { ErrorState } from '../components/ErrorState'
import { LoadingState } from '../components/LoadingState'
import { PageHeader } from '../components/PageHeader'
import { SportBadge } from '../components/SportBadge'
import type { CatalogSet, CatalogSetCard } from '../types/catalogImport'

export function CatalogSetDetailPage() {
  const { setId } = useParams<{ setId: string }>()
  const [catalogSet, setCatalogSet] = useState<CatalogSet | null>(null)
  const [cards, setCards] = useState<CatalogSetCard[]>([])
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  async function load(search = query) {
    if (!setId) {
      setError('Missing set id.')
      setLoading(false)
      return
    }
    setLoading(true)
    setError(null)
    try {
      const [setData, cardData] = await Promise.all([
        getCatalogSet(setId),
        listCatalogSetCards(setId, { q: search.trim() || undefined, limit: 100 }),
      ])
      setCatalogSet(setData)
      setCards(cardData)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load catalog set.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load('')
  }, [setId])

  if (loading && !catalogSet) return <LoadingState message="Loading set…" />
  if (error || !catalogSet) {
    return (
      <ErrorState
        title="Catalog set unavailable"
        message={error ?? 'Not found'}
        onRetry={() => void load()}
      />
    )
  }

  return (
    <div className="page">
      <PageHeader
        title={catalogSet.product_name}
        description={`${catalogSet.season} · ${catalogSet.manufacturer} · ${catalogSet.card_count} cards`}
        actions={
          <Link to="/catalog" className="button button--ghost">
            Back to catalog
          </Link>
        }
      />

      <div className="detail-hero">
        <SportBadge sport={catalogSet.sport} />
        <span className="chip">{catalogSet.source_name}</span>
      </div>

      <section className="filters" aria-label="Set card search">
        <label className="field">
          <span>Search cards in this set</span>
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Player or card number"
          />
        </label>
        <div className="field" style={{ justifyContent: 'flex-end' }}>
          <span>&nbsp;</span>
          <button
            type="button"
            className="button button--secondary"
            onClick={() => void load(query)}
          >
            Search
          </button>
        </div>
      </section>

      <div className="table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Player</th>
              <th>Team</th>
              <th>Parallel</th>
              <th>Flags</th>
            </tr>
          </thead>
          <tbody>
            {cards.map((card) => (
              <tr key={card.id}>
                <td>{card.card_number}</td>
                <td>{card.player_name}</td>
                <td>{card.team ?? '—'}</td>
                <td>{card.parallel ?? '—'}</td>
                <td>
                  {card.rookie_card ? <span className="chip chip--rookie">RC</span> : null}
                  {card.autograph ? <span className="chip">Auto</span> : null}
                  {card.memorabilia ? <span className="chip">Mem</span> : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
