import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { deleteCard, exportCardsCsv, searchCards, updateCard } from '../api/cards'
import { listCollections } from '../api/collections'
import { ApiError } from '../api/client'
import { CardGrid } from '../components/CardGrid'
import { CardTable } from '../components/CardTable'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { EmptyState } from '../components/EmptyState'
import { ErrorState } from '../components/ErrorState'
import { LoadingState } from '../components/LoadingState'
import { OverflowMenu } from '../components/OverflowMenu'
import { PageHeader } from '../components/PageHeader'
import {
  CARD_CONDITIONS,
  CARD_CONDITION_LABELS,
  CARD_SORT_OPTIONS,
  type Card,
  type CardSearchParams,
  type CardSort,
  type Sport,
} from '../types/card'
import type { Collection } from '../types/collection'
import { collectionLabel } from '../utils/collections'
import { useDebouncedValue } from '../utils/debounce'

type CollectionFilter = 'all' | 'unfiled' | string
type TriFilter = 'all' | 'yes' | 'no'
type ViewMode = 'grid' | 'table'

const VIEW_STORAGE_KEY = 'cardvault.cardsView'
const PAGE_SIZE = 50

function readViewMode(): ViewMode {
  try {
    const stored = localStorage.getItem(VIEW_STORAGE_KEY)
    if (stored === 'grid' || stored === 'table') return stored
  } catch {
    // ignore
  }
  return 'table'
}

function parseTri(value: string | null): TriFilter {
  if (value === 'true' || value === '1' || value === 'yes') return 'yes'
  if (value === 'false' || value === '0' || value === 'no') return 'no'
  return 'all'
}

function triToBool(value: TriFilter): boolean | undefined {
  if (value === 'yes') return true
  if (value === 'no') return false
  return undefined
}

function isCardSort(value: string | null): value is CardSort {
  return CARD_SORT_OPTIONS.some((option) => option.value === value)
}

export function CardsPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [cards, setCards] = useState<Card[]>([])
  const [total, setTotal] = useState(0)
  const [collections, setCollections] = useState<Collection[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [exporting, setExporting] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<Card | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)
  const [busyCardIds, setBusyCardIds] = useState<Set<string>>(new Set())
  const [moreOpen, setMoreOpen] = useState(false)
  const [viewMode, setViewMode] = useState<ViewMode>(readViewMode)
  const [offset, setOffset] = useState(0)
  const requestIdRef = useRef(0)

  const [q, setQ] = useState(searchParams.get('q') ?? '')
  const debouncedQ = useDebouncedValue(q, 300)
  const [sportFilter, setSportFilter] = useState<Sport | 'all'>(() => {
    const sport = searchParams.get('sport')
    return sport === 'baseball' || sport === 'basketball' ? sport : 'all'
  })
  const [collectionFilter, setCollectionFilter] = useState<CollectionFilter>(
    searchParams.get('unfiled') === 'true'
      ? 'unfiled'
      : searchParams.get('collection_id') ?? 'all',
  )
  const [conditionFilter, setConditionFilter] = useState(searchParams.get('condition') ?? '')
  const [storageFilter, setStorageFilter] = useState(
    searchParams.get('storage') ?? searchParams.get('storage_location') ?? '',
  )
  const [favoriteFilter, setFavoriteFilter] = useState<TriFilter>(
    parseTri(searchParams.get('favorite')),
  )
  const [forTradeFilter, setForTradeFilter] = useState<TriFilter>(
    parseTri(searchParams.get('for_trade')),
  )
  const [gradedFilter, setGradedFilter] = useState<TriFilter>(
    parseTri(searchParams.get('graded')),
  )
  const [sort, setSort] = useState<CardSort>(() => {
    const value = searchParams.get('sort')
    return isCardSort(value) ? value : 'recently_added'
  })

  const searchParamsKey = useMemo(() => {
    const params: CardSearchParams = {
      q: debouncedQ.trim() || undefined,
      sport: sportFilter === 'all' ? undefined : sportFilter,
      collection_id:
        collectionFilter !== 'all' && collectionFilter !== 'unfiled'
          ? collectionFilter
          : undefined,
      unfiled: collectionFilter === 'unfiled' ? true : undefined,
      condition: conditionFilter || undefined,
      storage_location: storageFilter.trim() || undefined,
      favorite: triToBool(favoriteFilter),
      for_trade: triToBool(forTradeFilter),
      graded: triToBool(gradedFilter),
      sort,
      limit: PAGE_SIZE,
      offset,
    }
    return params
  }, [
    debouncedQ,
    sportFilter,
    collectionFilter,
    conditionFilter,
    storageFilter,
    favoriteFilter,
    forTradeFilter,
    gradedFilter,
    sort,
    offset,
  ])

  const activeFilterCount = useMemo(() => {
    let count = 0
    if (q.trim()) count += 1
    if (sportFilter !== 'all') count += 1
    if (collectionFilter !== 'all') count += 1
    if (conditionFilter) count += 1
    if (storageFilter.trim()) count += 1
    if (favoriteFilter !== 'all') count += 1
    if (forTradeFilter !== 'all') count += 1
    if (gradedFilter !== 'all') count += 1
    if (sort !== 'recently_added') count += 1
    return count
  }, [
    q,
    sportFilter,
    collectionFilter,
    conditionFilter,
    storageFilter,
    favoriteFilter,
    forTradeFilter,
    gradedFilter,
    sort,
  ])

  useEffect(() => {
    try {
      localStorage.setItem(VIEW_STORAGE_KEY, viewMode)
    } catch {
      // ignore
    }
  }, [viewMode])

  useEffect(() => {
    const next = new URLSearchParams()
    if (debouncedQ.trim()) next.set('q', debouncedQ.trim())
    if (sportFilter !== 'all') next.set('sport', sportFilter)
    if (collectionFilter === 'unfiled') next.set('unfiled', 'true')
    else if (collectionFilter !== 'all') next.set('collection_id', collectionFilter)
    if (conditionFilter) next.set('condition', conditionFilter)
    if (storageFilter.trim()) next.set('storage', storageFilter.trim())
    if (favoriteFilter === 'yes') next.set('favorite', 'true')
    if (favoriteFilter === 'no') next.set('favorite', 'false')
    if (forTradeFilter === 'yes') next.set('for_trade', 'true')
    if (forTradeFilter === 'no') next.set('for_trade', 'false')
    if (gradedFilter === 'yes') next.set('graded', 'true')
    if (gradedFilter === 'no') next.set('graded', 'false')
    if (sort !== 'recently_added') next.set('sort', sort)
    setSearchParams(next, { replace: true })
  }, [
    debouncedQ,
    sportFilter,
    collectionFilter,
    conditionFilter,
    storageFilter,
    favoriteFilter,
    forTradeFilter,
    gradedFilter,
    sort,
    setSearchParams,
  ])

  async function reloadCards() {
    const requestId = ++requestIdRef.current
    setLoading(true)
    setError(null)
    try {
      const result = await searchCards(searchParamsKey)
      if (requestId !== requestIdRef.current) return
      setCards(result.items)
      setTotal(result.total)
    } catch (err) {
      if (requestId !== requestIdRef.current) return
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to load cards. Is the API running?',
      )
      setCards([])
      setTotal(0)
    } finally {
      if (requestId === requestIdRef.current) setLoading(false)
    }
  }

  useEffect(() => {
    void listCollections()
      .then(setCollections)
      .catch(() => setCollections([]))
  }, [])

  useEffect(() => {
    void reloadCards()
  }, [searchParamsKey])

  const collectionLabels = useMemo(() => {
    const labels: Record<string, string> = {}
    for (const collection of collections) {
      labels[collection.id] = collectionLabel(collections, collection.id)
    }
    return labels
  }, [collections])

  function resetFilters() {
    setQ('')
    setSportFilter('all')
    setCollectionFilter('all')
    setConditionFilter('')
    setStorageFilter('')
    setFavoriteFilter('all')
    setForTradeFilter('all')
    setGradedFilter('all')
    setSort('recently_added')
    setOffset(0)
  }

  function markBusy(cardId: string, busy: boolean) {
    setBusyCardIds((current) => {
      const next = new Set(current)
      if (busy) next.add(cardId)
      else next.delete(cardId)
      return next
    })
  }

  function replaceCard(updated: Card) {
    setCards((current) =>
      current.map((card) => (card.id === updated.id ? updated : card)),
    )
  }

  async function runQuickUpdate(
    card: Card,
    payload: Parameters<typeof updateCard>[1],
  ) {
    markBusy(card.id, true)
    setActionError(null)
    try {
      const updated = await updateCard(card.id, payload)
      replaceCard(updated)
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Update failed.')
    } finally {
      markBusy(card.id, false)
    }
  }

  async function handleDelete() {
    if (!pendingDelete) return
    setDeleting(true)
    setActionError(null)
    try {
      await deleteCard(pendingDelete.id)
      setCards((current) => current.filter((card) => card.id !== pendingDelete.id))
      setTotal((current) => Math.max(0, current - 1))
      setPendingDelete(null)
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Failed to delete card.')
    } finally {
      setDeleting(false)
    }
  }

  async function handleExport() {
    setExporting(true)
    setActionError(null)
    try {
      await exportCardsCsv({
        ...searchParamsKey,
        limit: undefined,
        offset: undefined,
      })
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Export failed.')
    } finally {
      setExporting(false)
    }
  }

  function bumpFilterOffsetReset<T>(setter: (value: T) => void, value: T) {
    setter(value)
    setOffset(0)
  }

  if (error && cards.length === 0 && !loading) {
    return (
      <ErrorState
        title="Cards unavailable"
        message={error}
        onRetry={() => void reloadCards()}
      />
    )
  }

  const showingFrom = total === 0 ? 0 : offset + 1
  const showingTo = Math.min(offset + cards.length, total)
  const canPrev = offset > 0
  const canNext = offset + PAGE_SIZE < total

  return (
    <div className="page">
      <PageHeader
        title="Cards"
        description="Search and filter your inventory with grid or table views."
        actions={
          <div className="page-header__actions">
            <Link to="/cards/new" className="button button--primary">
              Add Card
            </Link>
            <OverflowMenu
              label="Cards page actions"
              triggerClassName="button button--ghost"
              items={[
                {
                  id: 'export',
                  label: exporting ? 'Exporting…' : 'Export CSV',
                  disabled: exporting || total === 0,
                  onSelect: () => void handleExport(),
                },
                {
                  id: 'view-table',
                  label: viewMode === 'table' ? 'Viewing table' : 'Switch to table',
                  disabled: viewMode === 'table',
                  onSelect: () => setViewMode('table'),
                },
                {
                  id: 'view-grid',
                  label: viewMode === 'grid' ? 'Viewing grid' : 'Switch to grid',
                  disabled: viewMode === 'grid',
                  onSelect: () => setViewMode('grid'),
                },
              ]}
            />
          </div>
        }
      />

      <section className="filters filters--cards" aria-label="Card filters">
        <div className="filters__toolbar">
          <p className="filters__count">
            {activeFilterCount > 0
              ? `${activeFilterCount} active filter${activeFilterCount === 1 ? '' : 's'}`
              : 'No active filters'}
            {total > 0 ? ` · ${total} result${total === 1 ? '' : 's'}` : null}
            {` · ${viewMode}`}
          </p>
        </div>

        <div className="filters__primary">
          <label className="field">
            <span>Search</span>
            <input
              type="search"
              value={q}
              onChange={(event) => bumpFilterOffsetReset(setQ, event.target.value)}
              placeholder="Player, set, team…"
            />
          </label>

          <label className="field">
            <span>Collection</span>
            <select
              value={collectionFilter}
              onChange={(event) =>
                bumpFilterOffsetReset(
                  setCollectionFilter,
                  event.target.value as CollectionFilter,
                )
              }
            >
              <option value="all">All folders</option>
              <option value="unfiled">Unfiled</option>
              {collections.map((collection) => (
                <option key={collection.id} value={collection.id}>
                  {collectionLabel(collections, collection.id)}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            <span>Sport</span>
            <select
              value={sportFilter}
              onChange={(event) =>
                bumpFilterOffsetReset(setSportFilter, event.target.value as Sport | 'all')
              }
            >
              <option value="all">All sports</option>
              <option value="baseball">Baseball</option>
              <option value="basketball">Basketball</option>
            </select>
          </label>

          <label className="field">
            <span>Condition</span>
            <select
              value={conditionFilter}
              onChange={(event) =>
                bumpFilterOffsetReset(setConditionFilter, event.target.value)
              }
            >
              <option value="">Any</option>
              {CARD_CONDITIONS.map((value) => (
                <option key={value} value={value}>
                  {CARD_CONDITION_LABELS[value]}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            <span>Sort</span>
            <select
              value={sort}
              onChange={(event) =>
                bumpFilterOffsetReset(setSort, event.target.value as CardSort)
              }
            >
              {CARD_SORT_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="filters__secondary">
          <label className="field field--checkbox field--filter-check">
            <input
              type="checkbox"
              checked={favoriteFilter === 'yes'}
              onChange={(event) =>
                bumpFilterOffsetReset(
                  setFavoriteFilter,
                  event.target.checked ? 'yes' : 'all',
                )
              }
            />
            <span>Favorites</span>
          </label>
          <label className="field field--checkbox field--filter-check">
            <input
              type="checkbox"
              checked={forTradeFilter === 'yes'}
              onChange={(event) =>
                bumpFilterOffsetReset(
                  setForTradeFilter,
                  event.target.checked ? 'yes' : 'all',
                )
              }
            />
            <span>For trade</span>
          </label>
          <label className="field field--checkbox field--filter-check">
            <input
              type="checkbox"
              checked={gradedFilter === 'yes'}
              onChange={(event) =>
                bumpFilterOffsetReset(
                  setGradedFilter,
                  event.target.checked ? 'yes' : 'all',
                )
              }
            />
            <span>Graded</span>
          </label>
          <button
            type="button"
            className="button button--ghost button--small"
            onClick={() => setMoreOpen((open) => !open)}
          >
            {moreOpen ? 'Fewer filters' : 'More filters'}
          </button>
          <button
            type="button"
            className="button button--ghost button--small"
            onClick={resetFilters}
            disabled={activeFilterCount === 0}
          >
            Clear
          </button>
        </div>

        {moreOpen ? (
          <div className="filters__more">
            <label className="field">
              <span>Storage</span>
              <input
                type="search"
                value={storageFilter}
                onChange={(event) =>
                  bumpFilterOffsetReset(setStorageFilter, event.target.value)
                }
                placeholder="Vault, binder…"
              />
            </label>
          </div>
        ) : null}
      </section>

      {actionError ? (
        <p className="inline-error" role="alert">
          {actionError}
        </p>
      ) : null}

      {loading && cards.length === 0 ? (
        <LoadingState message="Loading cards…" />
      ) : total === 0 && activeFilterCount === 0 ? (
        <EmptyState
          title="No cards yet"
          description="Start building your inventory by adding your first sports card."
          action={
            <Link to="/cards/new" className="button button--primary">
              Add Card
            </Link>
          }
        />
      ) : total === 0 ? (
        <EmptyState
          title="No matching cards"
          description="Try adjusting your search or filters."
          action={
            <button type="button" className="button button--secondary" onClick={resetFilters}>
              Clear filters
            </button>
          }
        />
      ) : (
        <>
          {loading ? <p className="muted filters__loading">Updating results…</p> : null}
          {viewMode === 'grid' ? (
            <CardGrid
              cards={cards}
              collectionLabels={collectionLabels}
              onDelete={setPendingDelete}
              onToggleFavorite={(card) =>
                void runQuickUpdate(card, { favorite: !card.favorite })
              }
              onToggleForTrade={(card) =>
                void runQuickUpdate(card, { for_trade: !card.for_trade })
              }
              onQuantityChange={(card, delta) => {
                const nextQty = card.quantity + delta
                if (nextQty < 1) return
                void runQuickUpdate(card, { quantity: nextQty })
              }}
              busyCardIds={busyCardIds}
            />
          ) : (
            <CardTable
              cards={cards}
              onDelete={setPendingDelete}
              showCollection
              collectionLabels={collectionLabels}
              onToggleFavorite={(card) =>
                void runQuickUpdate(card, { favorite: !card.favorite })
              }
              onToggleForTrade={(card) =>
                void runQuickUpdate(card, { for_trade: !card.for_trade })
              }
              onQuantityChange={(card, delta) => {
                const nextQty = card.quantity + delta
                if (nextQty < 1) return
                void runQuickUpdate(card, { quantity: nextQty })
              }}
              busyCardIds={busyCardIds}
            />
          )}

          <div className="pagination-bar">
            <p className="muted">
              Showing {showingFrom}–{showingTo} of {total}
            </p>
            <div className="table-actions">
              <button
                type="button"
                className="button button--ghost button--small"
                disabled={!canPrev || loading}
                onClick={() => setOffset((value) => Math.max(0, value - PAGE_SIZE))}
              >
                Previous
              </button>
              <button
                type="button"
                className="button button--ghost button--small"
                disabled={!canNext || loading}
                onClick={() => setOffset((value) => value + PAGE_SIZE)}
              >
                Next
              </button>
            </div>
          </div>
        </>
      )}

      <ConfirmDialog
        open={pendingDelete !== null}
        title="Delete card?"
        message={
          pendingDelete
            ? `Remove ${pendingDelete.player_name} (${pendingDelete.year} ${pendingDelete.set_name} #${pendingDelete.card_number}) from your inventory? This cannot be undone.`
            : ''
        }
        busy={deleting}
        onCancel={() => {
          if (!deleting) setPendingDelete(null)
        }}
        onConfirm={() => void handleDelete()}
      />
    </div>
  )
}
