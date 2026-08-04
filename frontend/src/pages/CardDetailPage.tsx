import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { deleteCard, getCard, getCardChecklistMatch, repairCardChecklistMatch, updateCard } from '../api/cards'
import { refreshCardValuation } from '../api/catalog'
import { getCollectionTree, listCollections } from '../api/collections'
import { ApiError } from '../api/client'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { ErrorState } from '../components/ErrorState'
import { LoadingState } from '../components/LoadingState'
import { PageHeader } from '../components/PageHeader'
import { SportBadge } from '../components/SportBadge'
import { StatusMessage } from '../components/StatusMessage'
import {
  CARD_CONDITIONS,
  CARD_CONDITION_LABELS,
  type Card,
} from '../types/card'
import type { Collection, CollectionTreeNode } from '../types/collection'
import { collectionLabel, flattenCollectionTree } from '../utils/collections'
import { resolveCardImage } from '../utils/cardImages'
import { formatDate, formatMoney } from '../utils/format'

function DetailRow({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="detail-row">
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  )
}

function display(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') {
    return '—'
  }
  return String(value)
}

interface EditFormState {
  quantity: string
  condition: string
  storage_location: string
  notes: string
  purchase_date: string
  favorite: boolean
  for_trade: boolean
  for_sale: boolean
  wishlist: boolean
}

function toEditForm(card: Card): EditFormState {
  return {
    quantity: String(card.quantity),
    condition: card.condition ?? '',
    storage_location: card.storage_location ?? '',
    notes: card.notes ?? '',
    purchase_date: card.purchase_date ?? '',
    favorite: card.favorite,
    for_trade: card.for_trade,
    for_sale: card.for_sale,
    wishlist: card.wishlist,
  }
}

export function CardDetailPage() {
  const { cardId } = useParams<{ cardId: string }>()
  const navigate = useNavigate()
  const [card, setCard] = useState<Card | null>(null)
  const [collections, setCollections] = useState<Collection[]>([])
  const [tree, setTree] = useState<CollectionTreeNode[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const [moveOpen, setMoveOpen] = useState(false)
  const [moveTarget, setMoveTarget] = useState('')
  const [moving, setMoving] = useState(false)
  const [moveMessage, setMoveMessage] = useState<string | null>(null)
  const [moveError, setMoveError] = useState<string | null>(null)
  const [refreshingValue, setRefreshingValue] = useState(false)
  const [refreshMessage, setRefreshMessage] = useState<string | null>(null)
  const [refreshError, setRefreshError] = useState<string | null>(null)
  const [editForm, setEditForm] = useState<EditFormState | null>(null)
  const [savingEdit, setSavingEdit] = useState(false)
  const [editMessage, setEditMessage] = useState<string | null>(null)
  const [editError, setEditError] = useState<string | null>(null)
  const [matchReview, setMatchReview] = useState<{
    status: string
    match: { checklist_entry_id: string; subset?: string | null; card_number?: string } | null
    candidates: Array<{ checklist_entry_id: string; subset?: string | null; card_number: string }>
  } | null>(null)
  const [matchBusy, setMatchBusy] = useState(false)

  async function loadCard() {
    if (!cardId) {
      setError('Missing card id.')
      setLoading(false)
      return
    }

    setLoading(true)
    setError(null)
    try {
      const [data, flat, treeData] = await Promise.all([
        getCard(cardId),
        listCollections(),
        getCollectionTree(),
      ])
      setCard(data)
      setEditForm(toEditForm(data))
      setCollections(flat)
      setTree(treeData.collections)
      setMoveTarget(data.collection_id ?? '')
      void getCardChecklistMatch(data.id)
        .then((suggestion) => {
          if (suggestion.status === 'ambiguous' || suggestion.status === 'suggested') {
            setMatchReview(suggestion)
          } else {
            setMatchReview(null)
          }
        })
        .catch(() => setMatchReview(null))
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setError('That card was not found.')
      } else if (err instanceof ApiError) {
        setError(err.message)
      } else {
        setError('Unable to load this card.')
      }
      setCard(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadCard()
  }, [cardId])

  async function handleDelete() {
    if (!card) return
    setDeleting(true)
    setDeleteError(null)
    try {
      await deleteCard(card.id)
      navigate('/cards')
    } catch (err) {
      const message =
        err instanceof ApiError ? err.message : 'Failed to delete card.'
      setDeleteError(message)
      setDeleting(false)
      setConfirmOpen(false)
    }
  }

  async function handleMove(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!card) return
    setMoving(true)
    setMoveError(null)
    setMoveMessage(null)
    try {
      const updated = await updateCard(card.id, {
        collection_id: moveTarget || null,
      })
      setCard(updated)
      setEditForm(toEditForm(updated))
      setMoveMessage('Card moved successfully.')
      setMoveOpen(false)
    } catch (err) {
      setMoveError(err instanceof ApiError ? err.message : 'Unable to move card.')
    } finally {
      setMoving(false)
    }
  }

  async function handleSaveEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!card || !editForm) return

    const quantity = Number(editForm.quantity)
    if (!Number.isInteger(quantity) || quantity < 1) {
      setEditError('Quantity must be a whole number of at least 1.')
      return
    }

    setSavingEdit(true)
    setEditError(null)
    setEditMessage(null)
    try {
      const updated = await updateCard(card.id, {
        quantity,
        condition: editForm.condition.trim() || null,
        storage_location: editForm.storage_location.trim() || null,
        notes: editForm.notes.trim() || null,
        purchase_date: editForm.purchase_date.trim() || null,
        favorite: editForm.favorite,
        for_trade: editForm.for_trade,
        for_sale: editForm.for_sale,
        wishlist: editForm.wishlist,
      })
      setCard(updated)
      setEditForm(toEditForm(updated))
      setEditMessage('Card details updated.')
    } catch (err) {
      setEditError(err instanceof ApiError ? err.message : 'Unable to save changes.')
    } finally {
      setSavingEdit(false)
    }
  }

  async function handleRefreshValue() {
    if (!card) return
    setRefreshingValue(true)
    setRefreshError(null)
    setRefreshMessage(null)
    try {
      const result = await refreshCardValuation(card.id)
      const updated = await getCard(card.id)
      setCard(updated)
      setEditForm(toEditForm(updated))
      const parts: string[] = []
      if (result.cache_hit) {
        parts.push('Cached CardSight pricing was used (still inside refresh cooldown).')
      } else {
        parts.push('CardSight pricing refreshed.')
      }
      if (result.manual_value_preserved) {
        parts.push('Manual estimate was preserved — use Apply Estimate flow when editing to replace it.')
      } else if (result.applied_to_card) {
        parts.push('Inventory estimate updated.')
      } else if (result.valuation.estimated_value == null) {
        parts.push('No trustworthy estimate was available.')
      }
      setRefreshMessage(parts.join(' '))
    } catch (err) {
      setRefreshError(
        err instanceof ApiError
          ? err.message
          : 'CardSight valuation unavailable. Manual values remain editable.',
      )
    } finally {
      setRefreshingValue(false)
    }
  }

  if (loading) {
    return <LoadingState message="Loading card…" />
  }

  if (error || !card || !editForm) {
    return (
      <ErrorState
        title="Card unavailable"
        message={error ?? 'Card not found.'}
        onRetry={() => void loadCard()}
      />
    )
  }

  const serialDisplay =
    card.serial_number !== null && card.serial_total !== null
      ? `${card.serial_number}/${card.serial_total}`
      : card.serial_number !== null
        ? String(card.serial_number)
        : '—'

  const folderLabel = collectionLabel(collections, card.collection_id)
  const conditionIsKnown = (CARD_CONDITIONS as readonly string[]).includes(
    editForm.condition,
  )

  return (
    <div className="page">
      <PageHeader
        title={card.player_name}
        description={`${card.year} ${card.set_name}${card.subset ? ` · ${card.subset}` : ''} · #${card.card_number}${card.team ? ` · ${card.team}` : ''}`}
        actions={
          <div className="page-header__actions">
            <Link to="/cards" className="button button--ghost">
              Back to cards
            </Link>
            <button
              type="button"
              className="button button--secondary"
              onClick={() => {
                setMoveTarget(card.collection_id ?? '')
                setMoveOpen(true)
                setMoveError(null)
              }}
            >
              Move
            </button>
            <button
              type="button"
              className="button button--danger"
              onClick={() => setConfirmOpen(true)}
            >
              Delete
            </button>
          </div>
        }
      />

      {deleteError ? (
        <p className="inline-error" role="alert">
          {deleteError}
        </p>
      ) : null}
      {moveMessage ? <StatusMessage tone="success" message={moveMessage} /> : null}

      {matchReview ? (
        <aside className="possible-match" aria-label="Checklist match review">
          <p className="possible-match__label">
            {matchReview.status === 'ambiguous' ? 'Review match' : 'Possible checklist match'}
          </p>
          {matchReview.status === 'suggested' && matchReview.match ? (
            <>
              <p className="possible-match__title">
                #{matchReview.match.card_number}
                {matchReview.match.subset ? ` · ${matchReview.match.subset}` : ''}
              </p>
              <button
                type="button"
                className="button button--secondary button--small"
                disabled={matchBusy}
                onClick={() => {
                  if (!card || !matchReview.match) return
                  setMatchBusy(true)
                  void repairCardChecklistMatch(card.id, {
                    checklistEntryId: matchReview.match.checklist_entry_id,
                  })
                    .then(() => loadCard())
                    .finally(() => setMatchBusy(false))
                }}
              >
                Use this match
              </button>
            </>
          ) : null}
          {matchReview.status === 'ambiguous' ? (
            <ul className="quiet-list">
              {matchReview.candidates.map((candidate) => (
                <li key={candidate.checklist_entry_id}>
                  <div className="quiet-list__item">
                    <span className="quiet-list__title">
                      #{candidate.card_number}
                      {candidate.subset ? ` · ${candidate.subset}` : ''}
                    </span>
                    <button
                      type="button"
                      className="button button--ghost button--small"
                      disabled={matchBusy}
                      onClick={() => {
                        if (!card) return
                        setMatchBusy(true)
                        void repairCardChecklistMatch(card.id, {
                          checklistEntryId: candidate.checklist_entry_id,
                        })
                          .then(() => loadCard())
                          .finally(() => setMatchBusy(false))
                      }}
                    >
                      Link
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          ) : null}
        </aside>
      ) : null}

      {(() => {
        const image = resolveCardImage(card)
        return (
          <section className="card-detail-image panel">
            {image.src ? (
              <>
                <img src={image.src} alt="" className="card-detail-image__img" />
                {image.label ? (
                  <p className="muted card-detail-image__label">{image.label}</p>
                ) : null}
              </>
            ) : (
              <p className="muted card-detail-image__empty">No image</p>
            )}
          </section>
        )
      })()}
      {editMessage ? <StatusMessage tone="success" message={editMessage} /> : null}

      <div className="detail-hero">
        <SportBadge sport={card.sport} />
        {(
          [
            card.rookie_card ? 'Rookie' : null,
            card.autograph ? 'Autograph' : null,
            card.memorabilia ? 'Memorabilia' : null,
          ].filter(Boolean) as string[]
        ).length > 0 ? (
          <p className="muted detail-meta-labels">
            {(
              [
                card.rookie_card ? 'Rookie' : null,
                card.autograph ? 'Autograph' : null,
                card.memorabilia ? 'Memorabilia' : null,
              ].filter(Boolean) as string[]
            ).join(' · ')}
          </p>
        ) : null}
        {card.favorite ? (
          <span className="status-badge status-badge--favorite">Favorite</span>
        ) : null}
        {card.for_trade ? (
          <span className="status-badge status-badge--trade">For trade</span>
        ) : null}
        {card.for_sale ? (
          <span className="status-badge status-badge--sale">For sale</span>
        ) : null}
        {card.wishlist ? (
          <span className="status-badge status-badge--wishlist">Wishlist</span>
        ) : null}
      </div>

      <section className="panel card-edit-panel">
        <h2>Edit inventory details</h2>
        {editError ? (
          <p className="inline-error" role="alert">
            {editError}
          </p>
        ) : null}
        <form className="card-form" onSubmit={(event) => void handleSaveEdit(event)}>
          <div className="form-grid">
            <label className="field">
              <span>Quantity</span>
              <input
                type="number"
                min={1}
                step={1}
                value={editForm.quantity}
                onChange={(event) =>
                  setEditForm((current) =>
                    current ? { ...current, quantity: event.target.value } : current,
                  )
                }
              />
            </label>
            <label className="field">
              <span>Condition</span>
              <select
                value={editForm.condition}
                onChange={(event) =>
                  setEditForm((current) =>
                    current ? { ...current, condition: event.target.value } : current,
                  )
                }
              >
                <option value="">None</option>
                {!conditionIsKnown && editForm.condition ? (
                  <option value={editForm.condition}>{editForm.condition}</option>
                ) : null}
                {CARD_CONDITIONS.map((value) => (
                  <option key={value} value={value}>
                    {CARD_CONDITION_LABELS[value]}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Storage location</span>
              <input
                type="text"
                value={editForm.storage_location}
                onChange={(event) =>
                  setEditForm((current) =>
                    current
                      ? { ...current, storage_location: event.target.value }
                      : current,
                  )
                }
              />
            </label>
            <label className="field">
              <span>Purchase date</span>
              <input
                type="date"
                value={editForm.purchase_date}
                onChange={(event) =>
                  setEditForm((current) =>
                    current
                      ? { ...current, purchase_date: event.target.value }
                      : current,
                  )
                }
              />
            </label>
            <label className="field field--full">
              <span>Notes</span>
              <textarea
                rows={3}
                value={editForm.notes}
                onChange={(event) =>
                  setEditForm((current) =>
                    current ? { ...current, notes: event.target.value } : current,
                  )
                }
              />
            </label>
            <label className="field field--checkbox">
              <input
                type="checkbox"
                checked={editForm.favorite}
                onChange={(event) =>
                  setEditForm((current) =>
                    current
                      ? { ...current, favorite: event.target.checked }
                      : current,
                  )
                }
              />
              <span>Favorite</span>
            </label>
            <label className="field field--checkbox">
              <input
                type="checkbox"
                checked={editForm.for_trade}
                onChange={(event) =>
                  setEditForm((current) =>
                    current
                      ? { ...current, for_trade: event.target.checked }
                      : current,
                  )
                }
              />
              <span>For trade</span>
            </label>
            <label className="field field--checkbox">
              <input
                type="checkbox"
                checked={editForm.for_sale}
                onChange={(event) =>
                  setEditForm((current) =>
                    current
                      ? { ...current, for_sale: event.target.checked }
                      : current,
                  )
                }
              />
              <span>For sale</span>
            </label>
            <label className="field field--checkbox">
              <input
                type="checkbox"
                checked={editForm.wishlist}
                onChange={(event) =>
                  setEditForm((current) =>
                    current
                      ? { ...current, wishlist: event.target.checked }
                      : current,
                  )
                }
              />
              <span>Wishlist</span>
            </label>
          </div>
          <div className="form-actions" style={{ justifyContent: 'flex-start' }}>
            <button type="submit" className="button button--primary" disabled={savingEdit}>
              {savingEdit ? 'Saving…' : 'Save changes'}
            </button>
          </div>
        </form>
      </section>

      <section className="detail-grid">
        <dl className="panel detail-panel">
          <h2>Card identity</h2>
          <DetailRow label="Sport" value={<SportBadge sport={card.sport} />} />
          <DetailRow label="Player" value={card.player_name} />
          <DetailRow label="Year" value={card.year} />
          <DetailRow label="Manufacturer" value={card.manufacturer} />
          <DetailRow label="Set" value={card.set_name} />
          <DetailRow label="Subset / insert" value={display(card.subset)} />
          <DetailRow label="Card number" value={`#${card.card_number}`} />
          <DetailRow label="Team" value={display(card.team)} />
          <DetailRow label="Parallel" value={display(card.parallel)} />
          <DetailRow label="Quantity" value={card.quantity} />
          <DetailRow
            label="Collection"
            value={
              card.collection_id ? (
                <Link to={`/collections/${card.collection_id}`}>{folderLabel}</Link>
              ) : (
                <Link to="/cards?unfiled=true">Unfiled</Link>
              )
            }
          />
        </dl>

        <dl className="panel detail-panel">
          <h2>Attributes</h2>
          <DetailRow label="Rookie card" value={card.rookie_card ? 'Yes' : 'No'} />
          <DetailRow label="Autograph" value={card.autograph ? 'Yes' : 'No'} />
          <DetailRow label="Memorabilia" value={card.memorabilia ? 'Yes' : 'No'} />
          <DetailRow label="Serial" value={serialDisplay} />
          <DetailRow label="Condition" value={display(card.condition)} />
          <DetailRow label="Grading company" value={display(card.grading_company)} />
          <DetailRow label="Grade" value={display(card.grade)} />
          <DetailRow label="Favorite" value={card.favorite ? 'Yes' : 'No'} />
          <DetailRow label="For trade" value={card.for_trade ? 'Yes' : 'No'} />
          <DetailRow label="For sale" value={card.for_sale ? 'Yes' : 'No'} />
          <DetailRow label="Wishlist" value={card.wishlist ? 'Yes' : 'No'} />
        </dl>

        <dl className="panel detail-panel">
          <h2>Value & storage</h2>
          <DetailRow label="Purchase price" value={formatMoney(card.purchase_price)} />
          <DetailRow
            label="Purchase date"
            value={card.purchase_date ? formatDate(card.purchase_date) : '—'}
          />
          <DetailRow label="Estimated value" value={formatMoney(card.estimated_value)} />
          {card.estimated_value ? (
            <DetailRow
              label="Value source"
              value={
                card.valuation_is_manual
                  ? 'Manual estimate'
                  : card.valuation_source || 'Estimate'
              }
            />
          ) : null}
          {card.catalog_provider === 'cardsight' && card.catalog_card_id ? (
            <DetailRow
              label="Online pricing"
              value={
                <div className="valuation-box valuation-box--compact">
                  <button
                    type="button"
                    className="button button--secondary button--small"
                    onClick={() => void handleRefreshValue()}
                    disabled={refreshingValue}
                  >
                    {refreshingValue ? 'Refreshing…' : 'Refresh value'}
                  </button>
                  {refreshMessage ? (
                    <StatusMessage tone="info" message={refreshMessage} />
                  ) : null}
                  {refreshError ? (
                    <StatusMessage tone="error" message={refreshError} />
                  ) : null}
                </div>
              }
            />
          ) : null}
          <DetailRow label="Storage location" value={display(card.storage_location)} />
          <DetailRow label="Notes" value={display(card.notes)} />
          <DetailRow label="Created" value={formatDate(card.created_at)} />
          <DetailRow label="Updated" value={formatDate(card.updated_at)} />
        </dl>

        <details className="quiet-details">
          <summary>More details</summary>
          <dl className="panel detail-panel">
            <DetailRow
              label="Image URL"
              value={display(card.image_url)}
            />
            <DetailRow
              label="Valuation updated"
              value={
                card.valuation_updated_at
                  ? formatDate(card.valuation_updated_at)
                  : '—'
              }
            />
            <DetailRow
              label="Catalog link"
              value={display(card.catalog_card_id)}
            />
          </dl>
        </details>
      </section>

      {moveOpen ? (
        <div className="dialog-backdrop" role="presentation" onClick={() => setMoveOpen(false)}>
          <div
            className="dialog dialog--form"
            role="dialog"
            aria-modal="true"
            aria-labelledby="move-card-title"
            onClick={(event) => event.stopPropagation()}
          >
            <h2 id="move-card-title">Move card</h2>
            {moveError ? (
              <p className="inline-error" role="alert">
                {moveError}
              </p>
            ) : null}
            <form onSubmit={(event) => void handleMove(event)}>
              <label className="field">
                <span>Collection folder</span>
                <select
                  value={moveTarget}
                  onChange={(event) => setMoveTarget(event.target.value)}
                >
                  <option value="">Unfiled</option>
                  {flattenCollectionTree(tree).map((option) => (
                    <option key={option.id} value={option.id}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </label>
              <div className="dialog__actions">
                <button
                  type="button"
                  className="button button--ghost"
                  onClick={() => setMoveOpen(false)}
                  disabled={moving}
                >
                  Cancel
                </button>
                <button type="submit" className="button button--primary" disabled={moving}>
                  {moving ? 'Moving…' : 'Move card'}
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}

      <ConfirmDialog
        open={confirmOpen}
        title="Delete card?"
        message={`Remove ${card.player_name} from your inventory? This cannot be undone.`}
        busy={deleting}
        onCancel={() => {
          if (!deleting) setConfirmOpen(false)
        }}
        onConfirm={() => void handleDelete()}
      />
    </div>
  )
}
