import {
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
} from 'react'
import { Link } from 'react-router-dom'
import {
  createFastEntry,
  searchFastEntry,
  undoFastEntry,
} from '../api/collections'
import { ApiError } from '../api/client'
import type { Collection } from '../types/collection'
import type {
  FastEntryCreateResponse,
  FastEntryResult,
  FastEntrySearchResponse,
} from '../types/fastEntry'
import { buildAddMissingHref } from '../utils/collectionProgress'
import { useDebouncedValue } from '../utils/debounce'
import { recordSessionCardAdded } from '../utils/usageSession'

export interface FastAddRecentItem {
  card_id: string
  card_number: string
  player_name: string
  subset?: string | null
  quantity: number
  previous_quantity?: number
  action: 'created' | 'quantity_incremented'
}

interface FastAddPanelProps {
  open: boolean
  collection: Collection
  hasChecklist: boolean
  onClose: () => void
  onAdded: (result: FastEntryCreateResponse) => void
  onOpenUploadChecklist?: () => void
  onAddCopy?: (item: FastEntryResult) => void
}

function resultMeta(item: FastEntryResult): string {
  return [item.subset, item.team].filter(Boolean).join(' · ')
}

export function FastAddPanel({
  open,
  collection,
  hasChecklist,
  onClose,
  onAdded,
  onOpenUploadChecklist,
  onAddCopy,
}: FastAddPanelProps) {
  const inputRef = useRef<HTMLInputElement | null>(null)
  const listId = useId()
  const [query, setQuery] = useState('')
  const debouncedQuery = useDebouncedValue(query.trim(), 120)
  const [search, setSearch] = useState<FastEntrySearchResponse | null>(null)
  const [searching, setSearching] = useState(false)
  const [selectedIndex, setSelectedIndex] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [confirmation, setConfirmation] = useState<string | null>(null)
  const [pendingOwned, setPendingOwned] = useState<FastEntryResult | null>(null)
  const [recent, setRecent] = useState<FastAddRecentItem[]>([])
  const [sessionCount, setSessionCount] = useState(0)

  useEffect(() => {
    if (!open) return
    setQuery('')
    setSearch(null)
    setError(null)
    setConfirmation(null)
    setPendingOwned(null)
    setSelectedIndex(0)
    const handle = window.setTimeout(() => inputRef.current?.focus(), 0)
    return () => window.clearTimeout(handle)
  }, [open])

  useEffect(() => {
    if (!open || !hasChecklist) return
    if (!debouncedQuery) {
      setSearch(null)
      setSearching(false)
      return
    }
    let cancelled = false
    setSearching(true)
    void searchFastEntry(collection.id, debouncedQuery)
      .then((data) => {
        if (cancelled) return
        setSearch(data)
        setSelectedIndex(0)
        setError(null)
      })
      .catch((err) => {
        if (cancelled) return
        setSearch(null)
        setError(err instanceof ApiError ? err.message : 'Search failed.')
      })
      .finally(() => {
        if (!cancelled) setSearching(false)
      })
    return () => {
      cancelled = true
    }
  }, [open, hasChecklist, collection.id, debouncedQuery])

  useEffect(() => {
    if (!confirmation) return
    const handle = window.setTimeout(() => setConfirmation(null), 2200)
    return () => window.clearTimeout(handle)
  }, [confirmation])

  if (!open) return null

  const results = search?.results ?? []
  const cardSet = collection.card_set

  async function addEntry(
    entry: FastEntryResult,
    duplicateBehavior: 'increment_quantity' | 'separate_copy' = 'increment_quantity',
  ) {
    setBusy(true)
    setError(null)
    try {
      const previousQuantity = entry.owned_quantity || 0
      const result = await createFastEntry(collection.id, {
        checklist_entry_id: entry.checklist_entry_id,
        duplicate_behavior: duplicateBehavior,
      })
      recordSessionCardAdded()
      setSessionCount((value) => value + 1)
      setRecent((current) =>
        [
          {
            card_id: result.card_id,
            card_number: result.card_number,
            player_name: result.player_name,
            subset: result.subset,
            quantity: result.quantity,
            previous_quantity:
              result.action === 'quantity_incremented'
                ? previousQuantity || result.quantity - 1
                : undefined,
            action: result.action,
          },
          ...current,
        ].slice(0, 5),
      )
      setConfirmation(result.confirmation)
      setPendingOwned(null)
      setQuery('')
      setSearch(null)
      setSelectedIndex(0)
      onAdded(result)
      window.requestAnimationFrame(() => inputRef.current?.focus())
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to add card.')
      window.requestAnimationFrame(() => inputRef.current?.focus())
    } finally {
      setBusy(false)
    }
  }

  async function handleSubmitExactOrSelected() {
    if (busy) return
    if (pendingOwned) {
      await addEntry(pendingOwned, 'increment_quantity')
      return
    }
    if (!search) return
    if (search.exact_match && search.results[0]) {
      const entry = search.results[0]
      if (entry.already_owned) {
        setPendingOwned(entry)
        return
      }
      await addEntry(entry)
      return
    }
    if (results.length > 0) {
      const entry = results[Math.min(selectedIndex, results.length - 1)]
      if (entry.already_owned) {
        setPendingOwned(entry)
        return
      }
      await addEntry(entry)
    }
  }

  function onInputKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Escape') {
      if (pendingOwned) {
        event.preventDefault()
        setPendingOwned(null)
        return
      }
      if (results.length > 0) {
        event.preventDefault()
        setSearch(null)
        return
      }
      event.preventDefault()
      onClose()
      return
    }
    if (event.key === 'ArrowDown' && results.length > 0) {
      event.preventDefault()
      setSelectedIndex((value) => Math.min(value + 1, results.length - 1))
      return
    }
    if (event.key === 'ArrowUp' && results.length > 0) {
      event.preventDefault()
      setSelectedIndex((value) => Math.max(value - 1, 0))
      return
    }
    if (event.key === 'Enter') {
      event.preventDefault()
      void handleSubmitExactOrSelected()
    }
  }

  async function handleUndo() {
    const latest = recent[0]
    if (!latest || busy) return
    setBusy(true)
    setError(null)
    try {
      await undoFastEntry(collection.id, {
        card_id: latest.card_id,
        previous_quantity: latest.previous_quantity,
      })
      setRecent((current) => current.slice(1))
      setSessionCount((value) => Math.max(0, value - 1))
      setConfirmation(`Undid #${latest.card_number}`)
      onAdded({
        action: 'created',
        card_id: latest.card_id,
        checklist_entry_id: '',
        card_number: latest.card_number,
        player_name: latest.player_name,
        quantity: latest.previous_quantity ?? 0,
        confirmation: `Undid #${latest.card_number}`,
        progress: {},
        unique_owned_count: 0,
        total_owned_copies: 0,
        missing_count: 0,
      })
      window.requestAnimationFrame(() => inputRef.current?.focus())
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Undo failed.')
    } finally {
      setBusy(false)
    }
  }

  const detailsHref = (() => {
    if (!cardSet) return `/cards/new?collection_id=${collection.id}`
    const selected =
      pendingOwned ||
      (search?.exact_match ? search.results[0] : results[selectedIndex]) ||
      null
    return buildAddMissingHref({
      collectionId: collection.id,
      collectionName: collection.name,
      year: cardSet.year,
      manufacturer: cardSet.manufacturer,
      brand: cardSet.brand,
      setName: cardSet.set_name || cardSet.release_name,
      releaseName: cardSet.release_name,
      setDisplayName: cardSet.display_name,
      sport: cardSet.sport,
      providerReleaseId: cardSet.provider_release_id,
      providerSetId: cardSet.provider_set_id,
      playerName: selected?.player_name || query,
      cardNumber: selected?.card_number || query,
      team: selected?.team,
      subset: selected?.subset,
      parallel: selected?.parallel,
      catalogProvider: cardSet.provider || 'local',
      catalogCardId: selected?.source_record_id,
      checklistEntryId: selected?.checklist_entry_id,
    })
  })()

  return (
    <section className="fast-add" aria-label="Fast Add">
      <div className="fast-add__header">
        <h2 className="fast-add__title">Fast Add</h2>
        <div className="fast-add__header-actions">
          {onAddCopy ? (
            <button
              type="button"
              className="text-link"
              disabled={
                !(
                  pendingOwned ||
                  search?.exact_match ||
                  (results.length > 0 && results[selectedIndex])
                )
              }
              onClick={() => {
                const selected =
                  pendingOwned ||
                  (search?.exact_match ? search.results[0] : results[selectedIndex]) ||
                  null
                if (selected) onAddCopy(selected)
              }}
            >
              Add Copy…
            </button>
          ) : (
            <Link to={detailsHref} className="text-link">
              Add Copy…
            </Link>
          )}
          <button type="button" className="button button--ghost button--small" onClick={onClose}>
            Close
          </button>
        </div>
      </div>

      {!hasChecklist ? (
        <div className="fast-add__empty">
          <p>Fast Add works with an imported checklist.</p>
          <div className="fast-add__empty-actions">
            {onOpenUploadChecklist ? (
              <button
                type="button"
                className="button button--primary button--small"
                onClick={onOpenUploadChecklist}
              >
                Import Set
              </button>
            ) : null}
            <Link to={detailsHref} className="button button--ghost button--small">
              Add manually
            </Link>
          </div>
        </div>
      ) : (
        <>
          <label className="fast-add__field">
            <span className="sr-only">Number, player, subset, or team</span>
            <input
              ref={inputRef}
              type="search"
              value={query}
              placeholder="Number, player, subset, or team"
              autoComplete="off"
              disabled={busy}
              aria-controls={listId}
              aria-expanded={results.length > 0}
              onChange={(event) => {
                setQuery(event.target.value)
                setPendingOwned(null)
                setError(null)
              }}
              onKeyDown={onInputKeyDown}
            />
          </label>

          {searching ? <p className="muted fast-add__status">Searching checklist…</p> : null}
          {confirmation ? (
            <p className="fast-add__confirm" role="status">
              {confirmation}
            </p>
          ) : null}
          {error ? (
            <p className="inline-error" role="alert">
              {error}
            </p>
          ) : null}

          {pendingOwned ? (
            <div className="fast-add__owned" role="status">
              <p className="fast-add__owned-title">Already owned</p>
              <p className="muted">Quantity: {pendingOwned.owned_quantity}</p>
              <div className="fast-add__owned-actions">
                <button
                  type="button"
                  className="button button--primary button--small"
                  disabled={busy}
                  onClick={() => void addEntry(pendingOwned, 'increment_quantity')}
                >
                  Add another
                </button>
                <button
                  type="button"
                  className="button button--ghost button--small"
                  disabled={busy}
                  onClick={() => void addEntry(pendingOwned, 'separate_copy')}
                >
                  Add as separate copy
                </button>
              </div>
            </div>
          ) : null}

          {!pendingOwned && results.length > 0 ? (
            <ul id={listId} className="fast-add__results" role="listbox">
              {results.map((item, index) => (
                <li key={item.checklist_entry_id}>
                  <button
                    type="button"
                    role="option"
                    aria-selected={index === selectedIndex}
                    className={`fast-add__result${
                      index === selectedIndex ? ' fast-add__result--active' : ''
                    }`}
                    disabled={busy}
                    onMouseEnter={() => setSelectedIndex(index)}
                    onClick={() => {
                      if (item.already_owned) {
                        setPendingOwned(item)
                        return
                      }
                      void addEntry(item)
                    }}
                  >
                    <span className="fast-add__result-number">{item.card_number}</span>
                    <span className="fast-add__result-title">{item.player_name}</span>
                    <span className="fast-add__result-meta">{resultMeta(item)}</span>
                    <span
                      className={`fast-add__owned-badge${
                        item.already_owned ? ' fast-add__owned-badge--owned' : ''
                      }`}
                    >
                      {item.already_owned ? 'Owned' : 'Missing'}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : null}

          {!pendingOwned &&
          debouncedQuery &&
          !searching &&
          search &&
          results.length === 0 ? (
            <div className="fast-add__empty">
              <p className="muted">{search.message || 'No checklist matches.'}</p>
              {onAddCopy ? null : (
                <Link to={detailsHref} className="text-link">
                  Add Copy…
                </Link>
              )}
            </div>
          ) : null}

          {sessionCount > 0 ? (
            <p className="muted fast-add__session">
              {sessionCount} card{sessionCount === 1 ? '' : 's'} added this session
            </p>
          ) : null}

          {recent.length > 0 ? (
            <div className="fast-add__recent">
              <div className="fast-add__recent-header">
                <p className="fast-add__recent-title">Recently added</p>
                <button
                  type="button"
                  className="button button--ghost button--small"
                  disabled={busy}
                  onClick={() => void handleUndo()}
                >
                  Undo
                </button>
              </div>
              <ul className="quiet-list">
                {recent.map((item) => (
                  <li key={`${item.card_id}-${item.quantity}`}>
                    <div className="quiet-list__item">
                      <span className="quiet-list__title">
                        #{item.card_number} · {item.player_name}
                      </span>
                      {item.subset ? (
                        <span className="quiet-list__meta">{item.subset}</span>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </>
      )}
    </section>
  )
}
