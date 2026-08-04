import { useEffect, useMemo, useState } from 'react'
import { createFastEntry } from '../api/collections'
import { listEntryVariants } from '../api/cardSets'
import { ApiError } from '../api/client'
import type { ChecklistVariant } from '../types/parallelDefinition'
import {
  VARIANT_STANDARD_VALUE,
  VARIANT_UNKNOWN_VALUE,
} from '../types/parallelDefinition'

export interface AddCopyIdentity {
  checklistEntryId: string
  playerName: string
  cardNumber: string
  subset?: string | null
  team?: string | null
}

interface AddCopyDialogProps {
  open: boolean
  collectionId: string
  cardSetId: string
  identity: AddCopyIdentity | null
  onClose: () => void
  onAdded: () => void
  onImportSet?: () => void
  embedded?: boolean
}

export function AddCopyDialog({
  open,
  collectionId,
  cardSetId,
  identity,
  onClose,
  onAdded,
  onImportSet,
  embedded = false,
}: AddCopyDialogProps) {
  const [variants, setVariants] = useState<ChecklistVariant[]>([])
  const [groupId, setGroupId] = useState('')
  const [variantSelect, setVariantSelect] = useState(VARIANT_STANDARD_VALUE)
  const [unknownVariant, setUnknownVariant] = useState('')
  const [serialNumber, setSerialNumber] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    setVariantSelect(VARIANT_STANDARD_VALUE)
    setUnknownVariant('')
    setSerialNumber('')
    setError(null)
    setBusy(false)
  }, [open, identity?.checklistEntryId])

  useEffect(() => {
    if (!open || !cardSetId || !identity?.checklistEntryId) return
    let cancelled = false
    void listEntryVariants(cardSetId, identity.checklistEntryId)
      .then((data) => {
        if (cancelled) return
        setGroupId(data.checklist_group_id)
        setVariants(data.items)
        const standard = data.items.find((item) => item.is_standard)
        if (standard) {
          setVariantSelect(standard.id || VARIANT_STANDARD_VALUE)
        } else if (data.items.length > 0 && !data.items.some((i) => i.is_standard)) {
          // Versions-only groups (e.g. Finals Pursuit): select first
          setVariantSelect(data.items[0].id || data.items[0].name)
        }
      })
      .catch(() => {
        if (!cancelled) {
          setVariants([])
          setGroupId('')
        }
      })
    return () => {
      cancelled = true
    }
  }, [open, cardSetId, identity?.checklistEntryId])

  const selectedVariant = useMemo(() => {
    if (
      variantSelect === VARIANT_STANDARD_VALUE ||
      variantSelect === VARIANT_UNKNOWN_VALUE
    ) {
      return variants.find((item) => item.is_standard) ?? null
    }
    return (
      variants.find((item) => item.id === variantSelect || item.name === variantSelect) ??
      null
    )
  }, [variants, variantSelect])

  const serialLimit =
    selectedVariant?.serial_limit ??
    (selectedVariant?.one_of_one ? 1 : null)

  const nonStandardOptions = variants.filter((item) => !item.is_standard)
  const hasStandard = variants.some((item) => item.is_standard)

  if (!open || !identity) return null

  async function handleAdd() {
    if (!identity) return
    setBusy(true)
    setError(null)
    try {
      let parallelValue = ''
      let checklistVariantId: string | undefined

      if (variantSelect === VARIANT_UNKNOWN_VALUE) {
        parallelValue = unknownVariant.trim()
        if (!parallelValue) {
          setError('Enter an unknown variant name, or choose Standard.')
          setBusy(false)
          return
        }
      } else if (selectedVariant) {
        checklistVariantId = selectedVariant.id ?? undefined
        parallelValue = selectedVariant.is_standard ? '' : selectedVariant.name
      } else if (variantSelect !== VARIANT_STANDARD_VALUE) {
        parallelValue = variantSelect
      }

      const serial =
        serialNumber.trim() !== '' ? Number(serialNumber) : undefined
      if (
        serialNumber.trim() !== '' &&
        (!Number.isInteger(serial) || (serial ?? 0) < 1)
      ) {
        setError('Serial number must be a positive whole number.')
        setBusy(false)
        return
      }

      await createFastEntry(collectionId, {
        checklist_entry_id: identity.checklistEntryId,
        duplicate_behavior: 'separate_copy',
        parallel: parallelValue,
        checklist_variant_id: checklistVariantId,
        serial_number: serial,
        serial_total: serialLimit ?? undefined,
      })
      onAdded()
      onClose()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to add card.')
    } finally {
      setBusy(false)
    }
  }

  const body = (
    <>
      {!embedded ? (
        <div className="dialog__header">
          <h2 id="add-copy-title">Add Copy</h2>
          <button type="button" className="button button--ghost" onClick={onClose}>
            Close
          </button>
        </div>
      ) : null}

      <div className="add-copy-identity" aria-label="Card identity">
        <p className="add-copy-identity__player">{identity.playerName}</p>
        <p className="add-copy-identity__meta">
          #{identity.cardNumber}
          {identity.subset ? ` · ${identity.subset}` : ''}
          {identity.team ? ` · ${identity.team}` : ''}
        </p>
      </div>

      {error ? (
        <p className="inline-error" role="alert">
          {error}
        </p>
      ) : null}

      <label className="field">
        <span>Variant</span>
        <select
          value={variantSelect}
          disabled={busy}
          onChange={(event) => {
            setVariantSelect(event.target.value)
            if (event.target.value !== VARIANT_UNKNOWN_VALUE) {
              setUnknownVariant('')
            }
          }}
        >
          {hasStandard ? (
            <option value={variants.find((v) => v.is_standard)?.id || VARIANT_STANDARD_VALUE}>
              Standard
            </option>
          ) : null}
          {nonStandardOptions.map((item) => (
            <option key={item.id ?? item.name} value={item.id ?? item.name}>
              {item.one_of_one || item.serial_limit === 1
                ? `${item.name} (1/1)`
                : item.serial_limit != null
                  ? `${item.name} /${item.serial_limit}`
                  : item.name}
            </option>
          ))}
          <option value={VARIANT_UNKNOWN_VALUE}>Unknown Variant</option>
        </select>
      </label>

      {variantSelect === VARIANT_UNKNOWN_VALUE ? (
        <label className="field">
          <span>Variant name</span>
          <input
            type="text"
            value={unknownVariant}
            disabled={busy}
            placeholder="Enter variant name"
            onChange={(event) => setUnknownVariant(event.target.value)}
          />
        </label>
      ) : null}

      {variants.length === 0 && onImportSet ? (
        <p className="muted">
          No variants for this group yet.{' '}
          <button type="button" className="text-link" onClick={onImportSet}>
            Import Set
          </button>
        </p>
      ) : null}

      {groupId ? (
        <p className="muted" style={{ fontSize: '0.85rem' }}>
          Showing variants for this checklist group only.
        </p>
      ) : null}

      {serialLimit != null ? (
        <label className="field">
          <span>Serial Number</span>
          <div className="serial-inline">
            <input
              type="number"
              min={1}
              step={1}
              value={serialNumber}
              disabled={busy}
              onChange={(event) => setSerialNumber(event.target.value)}
              aria-label="Serial number"
            />
            <span className="serial-inline__sep">/</span>
            <span className="serial-inline__total">{serialLimit}</span>
          </div>
        </label>
      ) : null}

      <div className="dialog__actions">
        {!embedded ? (
          <button
            type="button"
            className="button button--ghost"
            disabled={busy}
            onClick={onClose}
          >
            Cancel
          </button>
        ) : null}
        <button
          type="button"
          className="button button--primary"
          disabled={busy}
          onClick={() => void handleAdd()}
        >
          {busy ? 'Adding…' : 'Add Card'}
        </button>
      </div>
    </>
  )

  if (embedded) {
    return (
      <section className="panel add-copy-panel" aria-label="Add Copy">
        {body}
      </section>
    )
  }

  return (
    <div className="dialog-backdrop" role="presentation" onClick={onClose}>
      <div
        className="dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-copy-title"
        onClick={(event) => event.stopPropagation()}
      >
        {body}
      </div>
    </div>
  )
}
