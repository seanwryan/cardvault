import { useEffect, useState, type FormEvent } from 'react'
import type { CardSetSummary } from '../types/collection'
import type { CardSetUpdatePayload } from '../types/cardSet'

interface EditSetDetailsDialogProps {
  open: boolean
  cardSet: CardSetSummary
  busy?: boolean
  error?: string | null
  onClose: () => void
  onSubmit: (payload: CardSetUpdatePayload) => void
}

export function EditSetDetailsDialog({
  open,
  cardSet,
  busy = false,
  error = null,
  onClose,
  onSubmit,
}: EditSetDetailsDialogProps) {
  const [displayName, setDisplayName] = useState(cardSet.display_name)
  const [year, setYear] = useState(cardSet.year ?? '')
  const [manufacturer, setManufacturer] = useState(cardSet.manufacturer ?? '')
  const [brand, setBrand] = useState(cardSet.brand ?? '')
  const [sport, setSport] = useState(cardSet.sport ?? '')
  const [league, setLeague] = useState(cardSet.league ?? '')
  const [setName, setSetName] = useState(cardSet.set_name ?? '')
  const [releaseName, setReleaseName] = useState(cardSet.release_name ?? '')
  const [expectedCount, setExpectedCount] = useState(
    cardSet.expected_card_count != null ? String(cardSet.expected_card_count) : '',
  )

  useEffect(() => {
    if (!open) return
    setDisplayName(cardSet.display_name)
    setYear(cardSet.year ?? '')
    setManufacturer(cardSet.manufacturer ?? '')
    setBrand(cardSet.brand ?? '')
    setSport(cardSet.sport ?? '')
    setLeague(cardSet.league ?? '')
    setSetName(cardSet.set_name ?? '')
    setReleaseName(cardSet.release_name ?? '')
    setExpectedCount(
      cardSet.expected_card_count != null ? String(cardSet.expected_card_count) : '',
    )
  }, [open, cardSet])

  if (!open) return null

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const count = expectedCount.trim()
    onSubmit({
      display_name: displayName.trim(),
      year: year.trim() || null,
      manufacturer: manufacturer.trim() || null,
      brand: brand.trim() || null,
      sport: sport.trim() || null,
      league: league.trim() || null,
      set_name: setName.trim() || null,
      release_name: releaseName.trim() || null,
      expected_card_count: count ? Number(count) : null,
    })
  }

  return (
    <div className="dialog-backdrop" role="presentation" onClick={onClose}>
      <div
        className="dialog dialog--form"
        role="dialog"
        aria-modal="true"
        aria-labelledby="edit-set-details-title"
        onClick={(event) => event.stopPropagation()}
      >
        <h2 id="edit-set-details-title">Edit set details</h2>
        <p className="muted">
          Correct missing metadata for this linked set. Changes stay local until you
          refresh from the provider.
        </p>
        {error ? (
          <p className="inline-error" role="alert">
            {error}
          </p>
        ) : null}
        <form onSubmit={handleSubmit}>
          <label className="field">
            <span>
              Display name <em className="required">required</em>
            </span>
            <input
              type="text"
              value={displayName}
              onChange={(event) => setDisplayName(event.target.value)}
              required
              disabled={busy}
            />
          </label>
          <div className="form-grid">
            <label className="field">
              <span>Year / season</span>
              <input
                type="text"
                placeholder="2025-26"
                value={year}
                onChange={(event) => setYear(event.target.value)}
                disabled={busy}
              />
            </label>
            <label className="field">
              <span>Manufacturer</span>
              <input
                type="text"
                value={manufacturer}
                onChange={(event) => setManufacturer(event.target.value)}
                disabled={busy}
              />
            </label>
            <label className="field">
              <span>Brand</span>
              <input
                type="text"
                value={brand}
                onChange={(event) => setBrand(event.target.value)}
                disabled={busy}
              />
            </label>
            <label className="field">
              <span>Sport</span>
              <input
                type="text"
                value={sport}
                onChange={(event) => setSport(event.target.value)}
                disabled={busy}
              />
            </label>
            <label className="field">
              <span>League</span>
              <input
                type="text"
                value={league}
                onChange={(event) => setLeague(event.target.value)}
                disabled={busy}
              />
            </label>
            <label className="field">
              <span>Expected card count</span>
              <input
                type="number"
                min={0}
                value={expectedCount}
                onChange={(event) => setExpectedCount(event.target.value)}
                disabled={busy}
              />
            </label>
            <label className="field">
              <span>Set name</span>
              <input
                type="text"
                value={setName}
                onChange={(event) => setSetName(event.target.value)}
                disabled={busy}
              />
            </label>
            <label className="field">
              <span>Release name</span>
              <input
                type="text"
                value={releaseName}
                onChange={(event) => setReleaseName(event.target.value)}
                disabled={busy}
              />
            </label>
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
            <button type="submit" className="button button--primary" disabled={busy}>
              {busy ? 'Saving…' : 'Save details'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
