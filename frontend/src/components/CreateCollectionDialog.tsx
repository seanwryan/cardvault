import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import {
  createCollection,
  createCollectionFromCardSet,
  createCollectionFromManualSet,
} from '../api/collections'
import {
  searchCardSightCardSets,
  searchLocalCardSets,
} from '../api/cardSets'
import { ApiError } from '../api/client'
import { StatusMessage } from './StatusMessage'
import type { CardSetSearchItem } from '../types/cardSet'
import type { Collection, CollectionTreeNode } from '../types/collection'
import { flattenCollectionTree } from '../utils/collections'
import { useDebouncedValue } from '../utils/debounce'
import { titleCase } from '../utils/format'
import {
  EXTERNAL_SEARCH_MIN_CHARS,
  LOCAL_SEARCH_DEBOUNCE_MS,
  LOCAL_SEARCH_MIN_CHARS,
  beginExternalRequest,
  classifyExternalSearchFailure,
  classifyExternalWarning,
  createExternalSearchSession,
  getCachedExternalSearch,
  mergeSetSearchResults,
  messageForExternalStatus,
  normalizeSetSearchQuery,
  rememberExternalSearch,
  setSearchIdentityKey,
  shouldRunExternalSearch,
  type ExternalSearchSession,
  type ExternalSearchUxStatus,
} from '../utils/setSearch'

type DialogMode = 'chooser' | 'blank' | 'from-set'
type SetStep = 'search' | 'confirm' | 'manual'

interface CreateCollectionDialogProps {
  open: boolean
  tree: CollectionTreeNode[]
  defaultParentId?: string | null
  busy?: boolean
  error?: string | null
  onClose: () => void
  onCreated: (collection: Collection) => void
  onBusyChange?: (busy: boolean) => void
  onErrorChange?: (error: string | null) => void
}

function kindLabel(kind: string): string {
  if (kind === 'set') return 'Set'
  if (kind === 'release') return 'Release'
  return titleCase(kind)
}

function resultMeta(item: CardSetSearchItem): string {
  const parts = [
    item.year,
    item.manufacturer,
    [item.sport, item.league].filter(Boolean).join(' / ') || null,
    item.checklist_imported
      ? `Checklist ready (${item.checklist_card_count ?? 0})`
      : item.is_local
        ? 'Local set'
        : null,
  ].filter(Boolean)
  return parts.join(' · ')
}

export function CreateCollectionDialog({
  open,
  tree,
  defaultParentId = null,
  busy = false,
  error = null,
  onClose,
  onCreated,
  onBusyChange,
  onErrorChange,
}: CreateCollectionDialogProps) {
  const [mode, setMode] = useState<DialogMode>('chooser')
  const [setStep, setSetStep] = useState<SetStep>('search')

  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [parentId, setParentId] = useState('')

  const [searchQuery, setSearchQuery] = useState('')
  const trimmedQuery = searchQuery.trim()
  const localDebounced = useDebouncedValue(trimmedQuery, LOCAL_SEARCH_DEBOUNCE_MS)
  const normalizedTypedQuery = normalizeSetSearchQuery(trimmedQuery)

  const [localLoading, setLocalLoading] = useState(false)
  const [localResults, setLocalResults] = useState<CardSetSearchItem[]>([])

  const [externalLoading, setExternalLoading] = useState(false)
  const [externalResults, setExternalResults] = useState<CardSetSearchItem[]>([])
  const [externalStatus, setExternalStatus] =
    useState<ExternalSearchUxStatus | null>(null)
  const [externalQueryKey, setExternalQueryKey] = useState('')
  const [submittedExternalKey, setSubmittedExternalKey] = useState('')

  const [selected, setSelected] = useState<CardSetSearchItem | null>(null)
  const sessionRef = useRef<ExternalSearchSession>(createExternalSearchSession())

  const [manualName, setManualName] = useState('')
  const [manualYear, setManualYear] = useState('')
  const [manualSport, setManualSport] = useState('')
  const [manualLeague, setManualLeague] = useState('')
  const [manualManufacturer, setManualManufacturer] = useState('')
  const [manualBrand, setManualBrand] = useState('')
  const [manualCount, setManualCount] = useState('')
  const [manualDescription, setManualDescription] = useState('')

  function resetState(nextParent: string | null = defaultParentId) {
    setMode('chooser')
    setSetStep('search')
    setName('')
    setDescription('')
    setParentId(nextParent ?? '')
    setSearchQuery('')
    setLocalResults([])
    setLocalLoading(false)
    setExternalResults([])
    setExternalStatus(null)
    setExternalQueryKey('')
    setSubmittedExternalKey('')
    setExternalLoading(false)
    setSelected(null)
    sessionRef.current = createExternalSearchSession()
    setManualName('')
    setManualYear('')
    setManualSport('')
    setManualLeague('')
    setManualManufacturer('')
    setManualBrand('')
    setManualCount('')
    setManualDescription('')
    onErrorChange?.(null)
  }

  useEffect(() => {
    if (open) {
      resetState(defaultParentId)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- reset only when dialog opens / parent changes
  }, [open, defaultParentId])

  useEffect(() => {
    if (!open || mode !== 'from-set' || setStep !== 'search') return
    if (localDebounced.length < LOCAL_SEARCH_MIN_CHARS) {
      setLocalResults([])
      setLocalLoading(false)
      return
    }

    let cancelled = false
    setLocalLoading(true)

    void searchLocalCardSets(localDebounced)
      .then((data) => {
        if (!cancelled) {
          setLocalResults(Array.isArray(data.items) ? data.items : [])
        }
      })
      .catch(() => {
        if (!cancelled) setLocalResults([])
      })
      .finally(() => {
        if (!cancelled) setLocalLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [localDebounced, open, mode, setStep])

  async function runExternalSetSearch(rawQuery: string) {
    const session = sessionRef.current
    const q = normalizeSetSearchQuery(rawQuery)
    if (q.length < EXTERNAL_SEARCH_MIN_CHARS) {
      setExternalStatus('unavailable')
      return
    }

    const cached = getCachedExternalSearch(session, q)
    if (cached) {
      setExternalResults(cached.items)
      setExternalStatus(cached.status)
      setExternalQueryKey(q)
      setSubmittedExternalKey(q)
      setExternalLoading(false)
      return
    }

    if (!shouldRunExternalSearch(q, session.searchedQueries)) {
      const prior = getCachedExternalSearch(session, q)
      if (prior) {
        setExternalResults(prior.items)
        setExternalStatus(prior.status)
        setExternalQueryKey(q)
        setSubmittedExternalKey(q)
      }
      return
    }

    const { isCurrent } = beginExternalRequest(session)
    setExternalLoading(true)
    setExternalStatus(null)
    setExternalResults([])
    setExternalQueryKey(q)
    setSubmittedExternalKey(q)

    try {
      const data = await searchCardSightCardSets(rawQuery.trim())
      if (!isCurrent()) return
      const items = Array.isArray(data.items) ? data.items : []
      const warningStatus = classifyExternalWarning(data.warning)
      const status: ExternalSearchUxStatus = warningStatus ?? 'ok'
      rememberExternalSearch(session, q, items, status)
      setExternalResults(items)
      setExternalStatus(status)
    } catch (err) {
      if (!isCurrent()) return
      const status = classifyExternalSearchFailure(err)
      rememberExternalSearch(session, q, [], status)
      setExternalResults([])
      setExternalStatus(status)
    } finally {
      if (isCurrent()) setExternalLoading(false)
    }
  }

  const combinedResults = useMemo(() => {
    const external =
      externalQueryKey === submittedExternalKey ? externalResults : []
    return mergeSetSearchResults(localResults, external)
  }, [
    localResults,
    externalResults,
    externalQueryKey,
    submittedExternalKey,
  ])

  const activeExternalStatus =
    externalQueryKey === submittedExternalKey ? externalStatus : null

  const searching = localLoading || externalLoading
  const queryReadyForResults = trimmedQuery.length >= LOCAL_SEARCH_MIN_CHARS
  const waitingOnDebounce =
    queryReadyForResults && trimmedQuery !== localDebounced

  if (!open) return null

  const options = flattenCollectionTree(tree)

  function setBusy(next: boolean) {
    onBusyChange?.(next)
  }

  function setErr(message: string | null) {
    onErrorChange?.(message)
  }

  function goManual() {
    setSetStep('manual')
    setErr(null)
    if (!manualName.trim() && searchQuery.trim()) {
      setManualName(searchQuery.trim())
    }
  }

  async function handleBlankSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setErr(null)
    try {
      const created = await createCollection({
        name: name.trim(),
        description: description.trim() || null,
        parent_id: parentId || null,
      })
      onCreated(created)
    } catch (err) {
      setErr(err instanceof ApiError ? err.message : 'Unable to create collection.')
    } finally {
      setBusy(false)
    }
  }

  function selectItem(item: CardSetSearchItem) {
    setSelected(item)
    setSetStep('confirm')
    setErr(null)
  }

  async function handleCreateFromSet() {
    if (!selected) return
    setBusy(true)
    setErr(null)
    try {
      const created = await createCollectionFromCardSet({
        parent_id: parentId || null,
        provider: selected.provider,
        provider_set_id: selected.provider_set_id,
        provider_release_id: selected.provider_release_id,
        display_name: selected.display_name,
        year: selected.year,
        sport: selected.sport,
        league: selected.league,
        manufacturer: selected.manufacturer,
        brand: selected.brand,
        set_name: selected.set_name,
        release_name: selected.release_name,
        expected_card_count: selected.expected_card_count,
        image_url: selected.image_url,
        provider_metadata: selected.provider_metadata ?? null,
      })
      onCreated(created)
    } catch (err) {
      setErr(
        err instanceof ApiError
          ? err.message
          : 'Unable to create set collection.',
      )
    } finally {
      setBusy(false)
    }
  }

  async function handleManualSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setErr(null)
    try {
      const countTrimmed = manualCount.trim()
      const created = await createCollectionFromManualSet({
        parent_id: parentId || null,
        display_name: manualName.trim(),
        year: manualYear.trim() || null,
        sport: manualSport.trim() || null,
        league: manualLeague.trim() || null,
        manufacturer: manualManufacturer.trim() || null,
        brand: manualBrand.trim() || null,
        expected_card_count: countTrimmed ? Number(countTrimmed) : null,
        description: manualDescription.trim() || null,
      })
      onCreated(created)
    } catch (err) {
      setErr(
        err instanceof ApiError
          ? err.message
          : 'Unable to create manual set collection.',
      )
    } finally {
      setBusy(false)
    }
  }

  function renderParentSelect(id: string) {
    return (
      <label className="field">
        <span>
          Parent folder <em className="optional">optional</em>
        </span>
        <select
          id={id}
          value={parentId}
          onChange={(event) => setParentId(event.target.value)}
          disabled={busy}
        >
          <option value="">None (root collection)</option>
          {options.map((option) => (
            <option key={option.id} value={option.id}>
              {option.label}
            </option>
          ))}
        </select>
      </label>
    )
  }

  function renderResults() {
    const showSearching = searching || waitingOnDebounce
    const statusMessage =
      activeExternalStatus && activeExternalStatus !== 'ok'
        ? messageForExternalStatus(activeExternalStatus)
        : null

    return (
      <section className="set-search__section">
        <div className="set-search__section-header">
          <h3>Results</h3>
          {showSearching ? <span className="muted">Searching…</span> : null}
        </div>

        {statusMessage ? (
          <StatusMessage tone="info" message={statusMessage} />
        ) : null}

        {!showSearching &&
        queryReadyForResults &&
        combinedResults.length === 0 &&
        !statusMessage ? (
          <p className="muted set-search__empty">No matching sets found</p>
        ) : null}

        {!queryReadyForResults ? (
          <p className="muted set-search__empty">
            Type at least {LOCAL_SEARCH_MIN_CHARS} characters to search.
          </p>
        ) : null}

        {combinedResults.length > 0 ? (
          <ul className="set-search-results">
            {combinedResults.map((item) => (
              <li key={setSearchIdentityKey(item)}>
                <button
                  type="button"
                  className="set-search-result"
                  onClick={() => selectItem(item)}
                  disabled={busy}
                >
                  {item.image_url ? (
                    <img
                      src={item.image_url}
                      alt=""
                      className="set-search-result__image"
                    />
                  ) : (
                    <div className="set-search-result__image set-search-result__image--empty" />
                  )}
                  <div className="set-search-result__body">
                    <p className="set-search-result__title">{item.display_name}</p>
                    <p className="set-search-result__meta">{resultMeta(item)}</p>
                    <div className="set-search-result__tags">
                      <span className="chip">{kindLabel(item.result_kind)}</span>
                      {item.is_local ? (
                        <span className="chip">In library</span>
                      ) : null}
                      {item.expected_card_count != null ? (
                        <span className="chip">
                          {item.expected_card_count} cards
                        </span>
                      ) : null}
                    </div>
                  </div>
                </button>
              </li>
            ))}
          </ul>
        ) : null}

        {(statusMessage ||
          (!showSearching &&
            queryReadyForResults &&
            combinedResults.length === 0)) && (
          <div className="set-search__manual-prompt">
            <button
              type="button"
              className="button button--secondary"
              onClick={goManual}
              disabled={busy}
            >
              Define set manually
            </button>
          </div>
        )}
      </section>
    )
  }

  return (
    <div className="dialog-backdrop" role="presentation" onClick={onClose}>
      <div
        className={`dialog dialog--form${
          mode === 'from-set' ? ' dialog--wide' : ''
        }`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="create-collection-title"
        onClick={(event) => event.stopPropagation()}
      >
        <h2 id="create-collection-title">
          {mode === 'chooser'
            ? 'Create collection'
            : mode === 'blank'
              ? 'Blank collection'
              : setStep === 'manual'
                ? 'Define set manually'
                : setStep === 'confirm'
                  ? 'Confirm set collection'
                  : 'From card set'}
        </h2>

        {error ? (
          <p className="inline-error" role="alert">
            {error}
          </p>
        ) : null}

        {mode === 'chooser' ? (
          <div className="create-mode-chooser">
            <p className="muted">
              Start with an empty folder, or link a tracked card set.
            </p>
            <div className="create-mode-chooser__grid">
              <button
                type="button"
                className="create-mode-card"
                onClick={() => setMode('blank')}
              >
                <strong>Blank collection</strong>
                <span className="muted">
                  Name a folder and nest it under a parent if you want.
                </span>
              </button>
              <button
                type="button"
                className="create-mode-card"
                onClick={() => setMode('from-set')}
              >
                <strong>Use existing card set</strong>
                <span className="muted">
                  Reuse a local CardSet and its checklist for another collection —
                  no reimport or API calls required.
                </span>
              </button>
              <button
                type="button"
                className="create-mode-card"
                onClick={() => setMode('from-set')}
              >
                <strong>Search for a card set</strong>
                <span className="muted">
                  Find a set locally or online and create a tracked folder.
                </span>
              </button>
            </div>
            <div className="dialog__actions">
              <button
                type="button"
                className="button button--ghost"
                onClick={onClose}
                disabled={busy}
              >
                Cancel
              </button>
            </div>
          </div>
        ) : null}

        {mode === 'blank' ? (
          <form onSubmit={(event) => void handleBlankSubmit(event)}>
            <label className="field">
              <span>
                Name <em className="required">required</em>
              </span>
              <input
                type="text"
                value={name}
                onChange={(event) => setName(event.target.value)}
                required
                autoFocus
                disabled={busy}
              />
            </label>
            <label className="field">
              <span>
                Description <em className="optional">optional</em>
              </span>
              <textarea
                rows={3}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                disabled={busy}
              />
            </label>
            {renderParentSelect('blank-parent')}
            <div className="dialog__actions">
              <button
                type="button"
                className="button button--ghost"
                onClick={() => setMode('chooser')}
                disabled={busy}
              >
                Back
              </button>
              <button
                type="submit"
                className="button button--primary"
                disabled={busy || !name.trim()}
              >
                {busy ? 'Creating…' : 'Create collection'}
              </button>
            </div>
          </form>
        ) : null}

        {mode === 'from-set' && setStep === 'search' ? (
          <div className="set-search">
            {renderParentSelect('set-parent')}

            <label className="field">
              <span>Search card sets</span>
              <div className="set-search__input-row">
                <input
                  type="search"
                  value={searchQuery}
                  onChange={(event) => setSearchQuery(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') {
                      event.preventDefault()
                      void runExternalSetSearch(searchQuery)
                    }
                  }}
                  placeholder="2023 Topps Chrome, NBA Hoops…"
                  autoFocus
                  disabled={busy}
                />
                <button
                  type="button"
                  className="button button--secondary"
                  disabled={
                    busy ||
                    externalLoading ||
                    normalizedTypedQuery.length < EXTERNAL_SEARCH_MIN_CHARS
                  }
                  onClick={() => void runExternalSetSearch(searchQuery)}
                  aria-label="Search all card databases"
                  title="Search all card databases"
                >
                  Search
                </button>
              </div>
            </label>
            <p className="muted set-search__hint">
              Local matches update as you type. Press Enter or Search to query all
              card databases.
            </p>

            <div className="set-search__actions">
              <button
                type="button"
                className="button button--ghost"
                disabled={
                  busy ||
                  externalLoading ||
                  normalizedTypedQuery.length < EXTERNAL_SEARCH_MIN_CHARS
                }
                onClick={() => void runExternalSetSearch(searchQuery)}
              >
                Search all card databases
              </button>
              <button
                type="button"
                className="button button--ghost"
                onClick={goManual}
                disabled={busy}
              >
                Define manually
              </button>
            </div>

            {renderResults()}

            <div className="dialog__actions">
              <button
                type="button"
                className="button button--ghost"
                onClick={() => setMode('chooser')}
                disabled={busy}
              >
                Back
              </button>
              <button
                type="button"
                className="button button--ghost"
                onClick={onClose}
                disabled={busy}
              >
                Cancel
              </button>
            </div>
          </div>
        ) : null}

        {mode === 'from-set' && setStep === 'confirm' && selected ? (
          <div className="set-confirm">
            {renderParentSelect('confirm-parent')}
            <div className="set-confirm__preview">
              {selected.image_url ? (
                <img
                  src={selected.image_url}
                  alt=""
                  className="set-confirm__image"
                />
              ) : (
                <div className="set-confirm__image set-confirm__image--empty" />
              )}
              <div>
                <p className="set-confirm__title">{selected.display_name}</p>
                <p className="muted">{resultMeta(selected)}</p>
                <div className="set-search-result__tags">
                  <span className="chip">{kindLabel(selected.result_kind)}</span>
                  {selected.is_local ? (
                    <span className="chip">In library</span>
                  ) : null}
                  {selected.expected_card_count != null ? (
                    <span className="chip">
                      {selected.expected_card_count} cards expected
                    </span>
                  ) : null}
                </div>
              </div>
            </div>
            <div className="dialog__actions">
              <button
                type="button"
                className="button button--ghost"
                onClick={() => {
                  setSetStep('search')
                  setSelected(null)
                }}
                disabled={busy}
              >
                Back
              </button>
              <button
                type="button"
                className="button button--primary"
                onClick={() => void handleCreateFromSet()}
                disabled={busy}
              >
                {busy ? 'Creating…' : 'Create Set Collection'}
              </button>
            </div>
          </div>
        ) : null}

        {mode === 'from-set' && setStep === 'manual' ? (
          <form onSubmit={(event) => void handleManualSubmit(event)}>
            <p className="muted" style={{ marginBottom: '0.85rem' }}>
              Create a checklist collection when search does not find a match.
            </p>
            {renderParentSelect('manual-parent')}
            <label className="field">
              <span>
                Display name <em className="required">required</em>
              </span>
              <input
                type="text"
                value={manualName}
                onChange={(event) => setManualName(event.target.value)}
                required
                autoFocus
                disabled={busy}
              />
            </label>
            <div className="form-grid form-grid--dialog">
              <label className="field">
                <span>
                  Year <em className="optional">optional</em>
                </span>
                <input
                  type="text"
                  value={manualYear}
                  onChange={(event) => setManualYear(event.target.value)}
                  disabled={busy}
                />
              </label>
              <label className="field">
                <span>
                  Sport <em className="optional">optional</em>
                </span>
                <input
                  type="text"
                  value={manualSport}
                  onChange={(event) => setManualSport(event.target.value)}
                  disabled={busy}
                />
              </label>
              <label className="field">
                <span>
                  League <em className="optional">optional</em>
                </span>
                <input
                  type="text"
                  value={manualLeague}
                  onChange={(event) => setManualLeague(event.target.value)}
                  disabled={busy}
                />
              </label>
              <label className="field">
                <span>
                  Manufacturer <em className="optional">optional</em>
                </span>
                <input
                  type="text"
                  value={manualManufacturer}
                  onChange={(event) => setManualManufacturer(event.target.value)}
                  disabled={busy}
                />
              </label>
              <label className="field">
                <span>
                  Brand <em className="optional">optional</em>
                </span>
                <input
                  type="text"
                  value={manualBrand}
                  onChange={(event) => setManualBrand(event.target.value)}
                  disabled={busy}
                />
              </label>
              <label className="field">
                <span>
                  Expected card count <em className="optional">optional</em>
                </span>
                <input
                  type="number"
                  min={0}
                  step={1}
                  value={manualCount}
                  onChange={(event) => setManualCount(event.target.value)}
                  disabled={busy}
                />
              </label>
            </div>
            <label className="field">
              <span>
                Description <em className="optional">optional</em>
              </span>
              <textarea
                rows={2}
                value={manualDescription}
                onChange={(event) => setManualDescription(event.target.value)}
                disabled={busy}
              />
            </label>
            <div className="dialog__actions">
              <button
                type="button"
                className="button button--ghost"
                onClick={() => setSetStep('search')}
                disabled={busy}
              >
                Back
              </button>
              <button
                type="submit"
                className="button button--primary"
                disabled={busy || !manualName.trim()}
              >
                {busy ? 'Creating…' : 'Create Set Collection'}
              </button>
            </div>
          </form>
        ) : null}
      </div>
    </div>
  )
}
