import { useEffect, useState, type FormEvent } from 'react'
import type { Collection } from '../types/collection'
import { flattenCollectionTree } from '../utils/collections'
import type { CollectionTreeNode } from '../types/collection'

interface CollectionFormDialogProps {
  open: boolean
  title: string
  submitLabel: string
  tree: CollectionTreeNode[]
  initial?: Partial<Collection>
  excludeId?: string
  busy?: boolean
  error?: string | null
  onClose: () => void
  onSubmit: (values: {
    name: string
    description: string | null
    parent_id: string | null
  }) => void
}

export function CollectionFormDialog({
  open,
  title,
  submitLabel,
  tree,
  initial,
  excludeId,
  busy = false,
  error = null,
  onClose,
  onSubmit,
}: CollectionFormDialogProps) {
  const [name, setName] = useState(initial?.name ?? '')
  const [description, setDescription] = useState(initial?.description ?? '')
  const [parentId, setParentId] = useState(initial?.parent_id ?? '')

  useEffect(() => {
    if (open) {
      setName(initial?.name ?? '')
      setDescription(initial?.description ?? '')
      setParentId(initial?.parent_id ?? '')
    }
  }, [open, initial])

  if (!open) return null

  const options = flattenCollectionTree(tree).filter(
    (option) => option.id !== excludeId,
  )

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    onSubmit({
      name: name.trim(),
      description: description.trim() || null,
      parent_id: parentId || null,
    })
  }

  return (
    <div className="dialog-backdrop" role="presentation" onClick={onClose}>
      <div
        className="dialog dialog--form"
        role="dialog"
        aria-modal="true"
        aria-labelledby="collection-form-title"
        onClick={(event) => event.stopPropagation()}
      >
        <h2 id="collection-form-title">{title}</h2>
        {error ? (
          <p className="inline-error" role="alert">
            {error}
          </p>
        ) : null}
        <form onSubmit={handleSubmit}>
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
            />
          </label>
          <label className="field">
            <span>
              Parent folder <em className="optional">optional</em>
            </span>
            <select
              value={parentId}
              onChange={(event) => setParentId(event.target.value)}
            >
              <option value="">None (root collection)</option>
              {options.map((option) => (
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
              onClick={onClose}
              disabled={busy}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="button button--primary"
              disabled={busy || !name.trim()}
            >
              {busy ? 'Saving…' : submitLabel}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
