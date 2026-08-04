import { useEffect, useState } from 'react'
import { Link, useNavigate, useOutletContext } from 'react-router-dom'
import {
  deleteCollection,
  getCollectionTree,
  updateCollection,
} from '../api/collections'
import { ApiError } from '../api/client'
import { CollectionFormDialog } from '../components/CollectionFormDialog'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { CreateCollectionDialog } from '../components/CreateCollectionDialog'
import { EmptyState } from '../components/EmptyState'
import { ErrorState } from '../components/ErrorState'
import { FolderIcon } from '../components/FolderIcon'
import { LoadingState } from '../components/LoadingState'
import { OverflowMenu } from '../components/OverflowMenu'
import { PageHeader } from '../components/PageHeader'
import type { Collection, CollectionTreeNode } from '../types/collection'

interface OutletCtx {
  refreshCollectionTree?: () => Promise<void>
}

export function CollectionsPage() {
  const navigate = useNavigate()
  const { refreshCollectionTree } = useOutletContext<OutletCtx>()
  const [tree, setTree] = useState<CollectionTreeNode[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [createOpen, setCreateOpen] = useState(false)
  const [editing, setEditing] = useState<Collection | null>(null)
  const [defaultParentId, setDefaultParentId] = useState<string | null>(null)
  const [formBusy, setFormBusy] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [pendingDelete, setPendingDelete] = useState<Collection | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

  async function loadTree() {
    setLoading(true)
    setError(null)
    try {
      const data = await getCollectionTree()
      setTree(data.collections)
      if (refreshCollectionTree) await refreshCollectionTree()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load collections.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadTree()
  }, [])

  async function handleEditSave(values: {
    name: string
    description: string | null
    parent_id: string | null
  }) {
    if (!editing) return
    setFormBusy(true)
    setFormError(null)
    try {
      await updateCollection(editing.id, values)
      setEditing(null)
      await loadTree()
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : 'Unable to save collection.')
    } finally {
      setFormBusy(false)
    }
  }

  async function handleDelete() {
    if (!pendingDelete) return
    setDeleting(true)
    setActionError(null)
    try {
      await deleteCollection(pendingDelete.id)
      setPendingDelete(null)
      await loadTree()
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.message : 'Unable to delete collection.',
      )
      setPendingDelete(null)
    } finally {
      setDeleting(false)
    }
  }

  function openCreate(parentId: string | null = null) {
    setDefaultParentId(parentId)
    setFormError(null)
    setCreateOpen(true)
  }

  if (loading) return <LoadingState message="Loading collections…" />
  if (error) {
    return (
      <ErrorState
        title="Collections unavailable"
        message={error}
        onRetry={() => void loadTree()}
      />
    )
  }

  return (
    <div className="page">
      <PageHeader
        title="Collections"
        description="Folders for organizing your cards."
        actions={
          <button
            type="button"
            className="button button--primary"
            onClick={() => openCreate(null)}
          >
            Create Collection
          </button>
        }
      />

      {actionError ? (
        <p className="inline-error" role="alert">
          {actionError}
        </p>
      ) : null}

      {tree.length === 0 ? (
        <EmptyState
          title="No collections yet"
          description="Create folders like Baseball, Basketball, or Trade Box to organize your cards."
          action={
            <button
              type="button"
              className="button button--primary"
              onClick={() => openCreate(null)}
            >
              Create Collection
            </button>
          }
        />
      ) : (
        <div className="folder-list">
          {tree.map((node) => (
            <CollectionFolderRow
              key={node.id}
              node={node}
              onEdit={(collection) => {
                setEditing(collection)
                setFormError(null)
              }}
              onAddChild={(parentId) => openCreate(parentId)}
              onDelete={setPendingDelete}
            />
          ))}
        </div>
      )}

      <CreateCollectionDialog
        open={createOpen}
        tree={tree}
        defaultParentId={defaultParentId}
        busy={formBusy}
        error={formError}
        onBusyChange={setFormBusy}
        onErrorChange={setFormError}
        onClose={() => {
          if (!formBusy) {
            setCreateOpen(false)
            setDefaultParentId(null)
            setFormError(null)
          }
        }}
        onCreated={(collection) => {
          setCreateOpen(false)
          setDefaultParentId(null)
          setFormError(null)
          if (collection.collection_type === 'set') {
            navigate(`/collections/${collection.id}`)
          } else {
            void loadTree()
          }
        }}
      />

      <CollectionFormDialog
        open={editing !== null}
        title="Edit collection"
        submitLabel="Save changes"
        tree={tree}
        initial={editing ?? undefined}
        excludeId={editing?.id}
        busy={formBusy}
        error={formError}
        onClose={() => {
          if (!formBusy) {
            setEditing(null)
            setFormError(null)
          }
        }}
        onSubmit={(values) => void handleEditSave(values)}
      />

      <ConfirmDialog
        open={pendingDelete !== null}
        title="Delete collection?"
        message={
          pendingDelete
            ? `Delete "${pendingDelete.name}"? This only works if the folder has no child folders and no cards.`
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

function CollectionFolderRow({
  node,
  depth = 0,
  onEdit,
  onAddChild,
  onDelete,
}: {
  node: CollectionTreeNode
  depth?: number
  onEdit: (collection: Collection) => void
  onAddChild: (parentId: string) => void
  onDelete: (collection: Collection) => void
}) {
  return (
    <div className="folder-row" style={{ paddingLeft: depth ? `${depth * 1.15}rem` : 0 }}>
      <div className="folder-row__main">
        <FolderIcon className="folder-row__icon" />
        <div className="folder-row__identity">
          <Link to={`/collections/${node.id}`} className="folder-row__name">
            {node.name}
          </Link>
          <p className="folder-row__meta">
            {node.direct_card_count} cards · {node.child_count} folders
            {node.collection_type === 'set' ? ' · Checklist' : ''}
            {node.description ? ` · ${node.description}` : ''}
          </p>
        </div>
        <OverflowMenu
          label={`Actions for ${node.name}`}
          items={[
            {
              id: 'add-child',
              label: 'Add child',
              onSelect: () => onAddChild(node.id),
            },
            {
              id: 'edit',
              label: 'Edit',
              onSelect: () => onEdit(node),
            },
            {
              id: 'delete',
              label: 'Delete',
              danger: true,
              onSelect: () => onDelete(node),
            },
          ]}
        />
      </div>
      {node.children.map((child) => (
        <CollectionFolderRow
          key={child.id}
          node={child}
          depth={depth + 1}
          onEdit={onEdit}
          onAddChild={onAddChild}
          onDelete={onDelete}
        />
      ))}
    </div>
  )
}
