import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useOutletContext, useParams } from 'react-router-dom'
import { deleteCard } from '../api/cards'
import { enrichCardSet, importChecklist, previewChecklistImport, reanalyzeChecklist, updateCardSet } from '../api/cardSets'
import {
  deleteCollection,
  getCollection,
  getCollectionProgress,
  getCollectionTree,
  listAllCollectionCards,
  listCollectionChecklist,
  listCollections,
  updateCollection,
} from '../api/collections'
import { ApiError } from '../api/client'
import {
  ChecklistBrowser,
  statusForTab,
  type CollectionInventoryTab,
} from '../components/ChecklistBrowser'
import { AddCopyDialog, type AddCopyIdentity } from '../components/AddCopyDialog'
import { ChecklistFileImportWizard } from '../components/ChecklistFileImportWizard'
import { CardTable } from '../components/CardTable'
import { CollectionFormDialog } from '../components/CollectionFormDialog'
import { CollectionProgressSection } from '../components/CollectionProgressSection'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { CreateCollectionDialog } from '../components/CreateCollectionDialog'
import { EditSetDetailsDialog } from '../components/EditSetDetailsDialog'
import { EmptyState } from '../components/EmptyState'
import { ErrorState } from '../components/ErrorState'
import { FastAddPanel } from '../components/FastAddPanel'
import { FolderIcon } from '../components/FolderIcon'
import { LoadingState } from '../components/LoadingState'
import { OverflowMenu } from '../components/OverflowMenu'
import { PageHeader } from '../components/PageHeader'
import type { Card } from '../types/card'
import type { Collection, CollectionTreeNode } from '../types/collection'
import type {
  ChecklistItem,
  ChecklistListParams,
  CollectionProgress,
} from '../types/collectionProgress'
import { buildCollectionPath } from '../utils/collections'

interface OutletCtx {
  refreshCollectionTree?: () => Promise<void>
}

function buildAddCardHref(collection: Collection): string {
  const params = new URLSearchParams({ collection_id: collection.id })
  const set = collection.card_set
  if (set) {
    params.set('collection_name', collection.name)
    if (set.year) params.set('year', set.year)
    if (set.manufacturer) params.set('manufacturer', set.manufacturer)
    if (set.brand) params.set('brand', set.brand)
    const setName = set.set_name || set.release_name || set.display_name
    if (setName) params.set('set_name', setName)
    if (set.release_name) params.set('release_name', set.release_name)
    if (set.display_name) params.set('set_display_name', set.display_name)
    if (set.sport) params.set('sport', set.sport)
    if (set.provider_release_id) {
      params.set('provider_release_id', set.provider_release_id)
    }
    if (set.provider_set_id) params.set('provider_set_id', set.provider_set_id)
  }
  return `/cards/new?${params.toString()}`
}

export function CollectionDetailPage() {
  const { collectionId } = useParams<{ collectionId: string }>()
  const navigate = useNavigate()
  const { refreshCollectionTree } = useOutletContext<OutletCtx>()

  const [collection, setCollection] = useState<Collection | null>(null)
  const [collections, setCollections] = useState<Collection[]>([])
  const [tree, setTree] = useState<CollectionTreeNode[]>([])
  const [cards, setCards] = useState<Card[]>([])
  const [progress, setProgress] = useState<CollectionProgress | null>(null)
  const [progressLoading, setProgressLoading] = useState(false)
  const [progressError, setProgressError] = useState<string | null>(null)
  const [inventoryTab, setInventoryTab] = useState<CollectionInventoryTab>('my-cards')
  const [checklistItems, setChecklistItems] = useState<ChecklistItem[]>([])
  const [checklistTotal, setChecklistTotal] = useState(0)
  const [checklistAvailableFilters, setChecklistAvailableFilters] = useState<
    Record<string, boolean>
  >({})
  const [checklistLoading, setChecklistLoading] = useState(false)
  const [checklistError, setChecklistError] = useState<string | null>(null)
  const [checklistFilters, setChecklistFilters] = useState<ChecklistListParams>({
    status: 'all',
    group: 'all',
    page: 1,
    page_size: 50,
    sort: 'card_number',
  })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [createOpen, setCreateOpen] = useState(false)
  const [editOpen, setEditOpen] = useState(false)
  const [editSetOpen, setEditSetOpen] = useState(false)
  const [formBusy, setFormBusy] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [setActionBusy, setSetActionBusy] = useState(false)
  const [setActionMessage, setSetActionMessage] = useState<string | null>(null)
  const [fileWizardOpen, setFileWizardOpen] = useState(false)
  const [addCopyIdentity, setAddCopyIdentity] = useState<AddCopyIdentity | null>(
    null,
  )
  const [fastAddOpen, setFastAddOpen] = useState(false)
  const [pendingDeleteCollection, setPendingDeleteCollection] =
    useState<Collection | null>(null)
  const [pendingDeleteCard, setPendingDeleteCard] = useState<Card | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

  async function loadProgress(id: string) {
    setProgressLoading(true)
    setProgressError(null)
    try {
      const data = await getCollectionProgress(id)
      setProgress(data)
    } catch (err) {
      if (err instanceof ApiError && err.status === 400) {
        setProgress(null)
        setProgressError(null)
      } else {
        setProgressError(
          err instanceof ApiError ? err.message : 'Unable to load progress.',
        )
      }
    } finally {
      setProgressLoading(false)
    }
  }

  async function loadChecklist(id: string, filters: ChecklistListParams) {
    setChecklistLoading(true)
    setChecklistError(null)
    try {
      const data = await listCollectionChecklist(id, filters)
      setChecklistItems(data.items)
      setChecklistTotal(data.total)
      setChecklistAvailableFilters(data.available_filters ?? {})
    } catch (err) {
      setChecklistError(
        err instanceof ApiError ? err.message : 'Unable to load checklist.',
      )
      setChecklistItems([])
      setChecklistTotal(0)
    } finally {
      setChecklistLoading(false)
    }
  }

  async function load() {
    if (!collectionId) {
      setError('Missing collection id.')
      setLoading(false)
      return
    }
    setLoading(true)
    setError(null)
    try {
      const [detail, flat, treeData, cardData] = await Promise.all([
        getCollection(collectionId),
        listCollections(),
        getCollectionTree(),
        listAllCollectionCards(collectionId),
      ])
      setCollection(detail)
      setCollections(flat)
      setTree(treeData.collections)
      setCards(cardData)
      if (detail.collection_type === 'set') {
        await loadProgress(detail.id)
      } else {
        setProgress(null)
      }
      if (refreshCollectionTree) await refreshCollectionTree()
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setError('That collection was not found.')
      } else {
        setError(err instanceof ApiError ? err.message : 'Unable to load collection.')
      }
      setCollection(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [collectionId])

  useEffect(() => {
    if (!collectionId || !collection?.card_set?.catalog_set_id) return
    if (inventoryTab === 'my-cards') return
    const nextFilters: ChecklistListParams = {
      ...checklistFilters,
      status: statusForTab(inventoryTab),
    }
    void loadChecklist(collectionId, nextFilters)
  }, [
    collectionId,
    collection?.card_set?.catalog_set_id,
    inventoryTab,
    checklistFilters.player,
    checklistFilters.team,
    checklistFilters.card_number,
    checklistFilters.subset,
    checklistFilters.group,
    checklistFilters.page,
    checklistFilters.page_size,
    checklistFilters.sort,
  ])

  const breadcrumb = useMemo(() => {
    if (!collection) return []
    return buildCollectionPath(collections, collection.id)
  }, [collection, collections])

  const childFolders = useMemo(() => {
    if (!collection) return []
    return collections
      .filter((item) => item.parent_id === collection.id)
      .sort((a, b) => a.name.localeCompare(b.name))
  }, [collection, collections])

  const ownedCardsById = useMemo(() => {
    const map = new Map<string, Card>()
    for (const card of cards) map.set(card.id, card)
    return map
  }, [cards])

  const isSetBacked = collection?.collection_type === 'set'
  const cardSet = collection?.card_set ?? null
  const hasChecklist = Boolean(cardSet?.catalog_set_id)
  const addCardHref = collection ? buildAddCardHref(collection) : '/cards/new'

  useEffect(() => {
    if (!isSetBacked) return
    function onKeyDown(event: KeyboardEvent) {
      if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) {
        return
      }
      const target = event.target as HTMLElement | null
      const tag = target?.tagName?.toLowerCase()
      if (
        tag === 'input' ||
        tag === 'textarea' ||
        tag === 'select' ||
        target?.isContentEditable
      ) {
        return
      }
      if (event.key === 'a' || event.key === 'A') {
        event.preventDefault()
        setFastAddOpen(true)
      }
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [isSetBacked])

  async function handleEditSave(values: {
    name: string
    description: string | null
    parent_id: string | null
  }) {
    if (!collection) return
    setFormBusy(true)
    setFormError(null)
    try {
      await updateCollection(collection.id, values)
      setEditOpen(false)
      await load()
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : 'Unable to save.')
    } finally {
      setFormBusy(false)
    }
  }

  async function handleDeleteCollection() {
    if (!pendingDeleteCollection) return
    setDeleting(true)
    setActionError(null)
    try {
      await deleteCollection(pendingDeleteCollection.id)
      setPendingDeleteCollection(null)
      if (pendingDeleteCollection.id === collection?.id) {
        navigate('/collections')
      } else {
        await load()
      }
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.message : 'Unable to delete collection.',
      )
      setPendingDeleteCollection(null)
    } finally {
      setDeleting(false)
    }
  }

  async function handleDeleteCard() {
    if (!pendingDeleteCard) return
    setDeleting(true)
    setActionError(null)
    try {
      await deleteCard(pendingDeleteCard.id)
      setCards((current) => current.filter((card) => card.id !== pendingDeleteCard.id))
      setPendingDeleteCard(null)
      await load()
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Unable to delete card.')
    } finally {
      setDeleting(false)
    }
  }

  async function runPreviewImport() {
    if (!cardSet) return
    setSetActionBusy(true)
    setSetActionMessage(null)
    setActionError(null)
    try {
      const preview = await previewChecklistImport(cardSet.id)
      const estimate =
        preview.estimated_card_count != null
          ? `About ${preview.estimated_card_count} cards.`
          : 'Checklist available online.'
      const warn = preview.warning ? `\n\n${preview.warning}` : ''
      window.alert(`${estimate}${warn}`)
      setSetActionMessage('Preview complete. Import when ready.')
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.message : 'Unable to preview checklist.',
      )
    } finally {
      setSetActionBusy(false)
    }
  }

  async function runImportChecklist() {
    if (!cardSet) return
    setSetActionBusy(true)
    setSetActionMessage(null)
    setActionError(null)
    try {
      const preview = await previewChecklistImport(cardSet.id)
      const estimate =
        preview.estimated_card_count != null
          ? `About ${preview.estimated_card_count} cards.`
          : 'Checklist available online.'
      const warn = preview.warning ? `\n\n${preview.warning}` : ''
      const ok = window.confirm(
        `${estimate}${warn}\n\nImport checklist now?`,
      )
      if (!ok) return
      const result = await importChecklist(cardSet.id)
      setSetActionMessage(`Imported ${result.cards_imported} checklist cards.`)
      await load()
      await refreshCollectionTree?.()
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.message : 'Unable to import checklist.',
      )
    } finally {
      setSetActionBusy(false)
    }
  }

  if (loading) return <LoadingState message="Loading collection…" />
  if (error || !collection) {
    return (
      <ErrorState
        title="Collection unavailable"
        message={error ?? 'Collection not found.'}
        onRetry={() => void load()}
      />
    )
  }

  const myCardsContent = (
    <>
      <div className="quiet-section__header" style={{ marginBottom: '0.85rem' }}>
        <h2 className="quiet-section__title">Cards in this folder</h2>
        <span className="muted">{cards.length} direct</span>
      </div>
      {cards.length === 0 && childFolders.length === 0 ? (
        <EmptyState
          title="This folder is empty"
          description="Add a child folder or assign cards directly to this collection."
          action={
            <Link to={addCardHref} className="button button--primary">
              Add card here
            </Link>
          }
        />
      ) : cards.length === 0 ? (
        <EmptyState
          title="No cards in this folder"
          description="Cards in nested folders are not listed here. Open a child folder or add a card directly."
          action={
            <Link to={addCardHref} className="button button--primary">
              Add card here
            </Link>
          }
        />
      ) : (
        <CardTable cards={cards} onDelete={setPendingDeleteCard} />
      )}
    </>
  )

  return (
    <div className="page">
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <Link to="/collections">Collections</Link>
        {breadcrumb.map((item, index) => (
          <span key={item.id} className="breadcrumb__item">
            <span className="breadcrumb__sep">/</span>
            {index === breadcrumb.length - 1 ? (
              <span aria-current="page">{item.name}</span>
            ) : (
              <Link to={`/collections/${item.id}`}>{item.name}</Link>
            )}
          </span>
        ))}
      </nav>

      <PageHeader
        title={collection.name}
        description={
          collection.description ??
          (isSetBacked
            ? hasChecklist
              ? 'Search the checklist to add cards and track completion.'
              : 'Upload a checklist to start collecting.'
            : 'A folder for organizing cards.')
        }
        actions={
          <div className="page-header__actions">
            {isSetBacked ? (
              <button
                type="button"
                className="button button--primary"
                onClick={() => setFastAddOpen(true)}
              >
                Add card
              </button>
            ) : (
              <Link to={addCardHref} className="button button--primary">
                Add card
              </Link>
            )}
            <OverflowMenu
              label="Collection actions"
              triggerClassName="button button--ghost"
              items={[
                ...(isSetBacked
                  ? [
                      {
                        id: 'add-details',
                        label: 'Add manually',
                        onSelect: () => navigate(addCardHref),
                      },
                    ]
                  : []),
                {
                  id: 'add-child',
                  label: 'Add child collection',
                  onSelect: () => {
                    setFormError(null)
                    setCreateOpen(true)
                  },
                },
                {
                  id: 'edit',
                  label: 'Edit',
                  onSelect: () => {
                    setFormError(null)
                    setEditOpen(true)
                  },
                },
                {
                  id: 'delete',
                  label: 'Delete',
                  danger: true,
                  onSelect: () => setPendingDeleteCollection(collection),
                },
              ]}
            />
          </div>
        }
      />

      {actionError ? (
        <p className="inline-error" role="alert">
          {actionError}
        </p>
      ) : null}

      {isSetBacked ? (
        <FastAddPanel
          open={fastAddOpen}
          collection={collection}
          hasChecklist={hasChecklist}
          onClose={() => setFastAddOpen(false)}
          onOpenUploadChecklist={() => {
            setFastAddOpen(false)
            setFileWizardOpen(true)
          }}
          onAddCopy={(item) => {
            setAddCopyIdentity({
              checklistEntryId: item.checklist_entry_id,
              playerName: item.player_name,
              cardNumber: item.card_number,
              subset: item.subset,
              team: item.team,
            })
          }}
          onAdded={() => {
            void load()
            if (collectionId && hasChecklist) {
              void loadChecklist(collectionId, {
                ...checklistFilters,
                status: statusForTab(inventoryTab),
              })
            }
          }}
        />
      ) : null}

      {isSetBacked && cardSet ? (
        <section className="set-identity set-identity--quiet" aria-label="Set">
          <div className="set-identity__main">
            {cardSet.image_url ? (
              <img src={cardSet.image_url} alt="" className="set-identity__image" />
            ) : null}
            <div className="set-identity__body">
              <p className="muted">
                {[
                  cardSet.year,
                  cardSet.manufacturer,
                  cardSet.sport,
                  hasChecklist
                    ? `${cardSet.checklist_card_count ?? 0} cards`
                    : 'No checklist yet',
                ]
                  .filter(Boolean)
                  .join(' · ')}
              </p>
              {setActionMessage ? (
                <p className="muted set-identity__message" role="status">
                  {setActionMessage}
                </p>
              ) : null}
            </div>
          </div>
          <div className="set-identity__actions">
            <button
              type="button"
              className="button button--primary"
              disabled={setActionBusy}
              onClick={() => setFileWizardOpen(true)}
            >
              Import Set
            </button>
            <OverflowMenu
              label="More set actions"
              triggerClassName="button button--ghost"
              items={[
                {
                  id: 'refresh',
                  label: setActionBusy ? 'Refreshing…' : 'Refresh details',
                  disabled: setActionBusy || !cardSet.provider_release_id,
                  onSelect: () => {
                    void (async () => {
                      setSetActionBusy(true)
                      setSetActionMessage(null)
                      setActionError(null)
                      try {
                        const result = await enrichCardSet(cardSet.id, { force: true })
                        setSetActionMessage(
                          result.changed_fields.length
                            ? 'Set details updated.'
                            : 'Set details are up to date.',
                        )
                        await load()
                        await refreshCollectionTree?.()
                      } catch (err) {
                        setActionError(
                          err instanceof ApiError
                            ? err.message
                            : 'Unable to refresh set details.',
                        )
                      } finally {
                        setSetActionBusy(false)
                      }
                    })()
                  },
                },
                {
                  id: 'reanalyze',
                  label: setActionBusy ? 'Updating…' : 'Update checklist labels',
                  disabled: setActionBusy || !hasChecklist,
                  onSelect: () => {
                    void (async () => {
                      setSetActionBusy(true)
                      setSetActionMessage(null)
                      setActionError(null)
                      try {
                        const result = await reanalyzeChecklist(cardSet.id)
                        setSetActionMessage(
                          result.message || 'Checklist labels updated.',
                        )
                        await load()
                        if (collectionId) {
                          void loadChecklist(collectionId, {
                            ...checklistFilters,
                            status: statusForTab(inventoryTab),
                          })
                        }
                      } catch (err) {
                        setActionError(
                          err instanceof ApiError
                            ? err.message
                            : 'Unable to update checklist labels.',
                        )
                      } finally {
                        setSetActionBusy(false)
                      }
                    })()
                  },
                },
                {
                  id: 'edit-set',
                  label: 'Edit set details',
                  disabled: setActionBusy,
                  onSelect: () => {
                    setFormError(null)
                    setEditSetOpen(true)
                  },
                },
                {
                  id: 'preview',
                  label: 'Preview online checklist',
                  disabled: setActionBusy,
                  onSelect: () => void runPreviewImport(),
                },
              ]}
            />
          </div>
        </section>
      ) : null}

      {isSetBacked ? (
        <CollectionProgressSection
          collection={collection}
          progress={progress}
          loading={progressLoading}
          error={progressError}
          busy={setActionBusy}
          onUploadChecklist={() => setFileWizardOpen(true)}
          onSearchOnline={() => void runImportChecklist()}
          onPreviewOnline={() => void runPreviewImport()}
        />
      ) : null}

      <section className="quiet-section" aria-label="Child folders">
        <div className="quiet-section__header">
          <h2 className="quiet-section__title">Child folders</h2>
          <span className="muted">{childFolders.length} direct</span>
        </div>
        {childFolders.length === 0 ? (
          <p className="muted">No nested folders yet.</p>
        ) : (
          <ul className="child-folder-list">
            {childFolders.map((child) => (
              <li key={child.id}>
                <Link to={`/collections/${child.id}`} className="child-folder-list__link">
                  <FolderIcon />
                  <span>{child.name}</span>
                  <span className="muted">{child.direct_card_count} cards</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      {isSetBacked && hasChecklist ? (
        <ChecklistBrowser
          collection={collection}
          tab={inventoryTab}
          items={checklistItems}
          total={checklistTotal}
          page={checklistFilters.page ?? 1}
          pageSize={checklistFilters.page_size ?? 50}
          filters={checklistFilters}
          availableFilters={checklistAvailableFilters}
          loading={checklistLoading}
          error={checklistError}
          ownedCardsById={ownedCardsById}
          onTabChange={(tab) => {
            setInventoryTab(tab)
            setChecklistFilters((current) => ({
              ...current,
              status: statusForTab(tab),
              page: 1,
            }))
          }}
          onFiltersChange={setChecklistFilters}
          onPageChange={(page) =>
            setChecklistFilters((current) => ({ ...current, page }))
          }
          onRetry={() => {
            if (collectionId) void loadChecklist(collectionId, checklistFilters)
          }}
          onAddCopy={(item) => {
            if (!item.id) return
            setAddCopyIdentity({
              checklistEntryId: item.id,
              playerName: item.player_name || 'Unknown',
              cardNumber: item.card_number || '—',
              subset: item.subset,
              team: item.team,
            })
          }}
          myCardsContent={myCardsContent}
        />
      ) : (
        <section>{myCardsContent}</section>
      )}

      {cardSet ? (
        <AddCopyDialog
          open={Boolean(addCopyIdentity)}
          collectionId={collection.id}
          cardSetId={cardSet.id}
          identity={addCopyIdentity}
          onClose={() => setAddCopyIdentity(null)}
          onImportSet={() => {
            setAddCopyIdentity(null)
            setFileWizardOpen(true)
          }}
          onAdded={() => {
            void load()
            if (collectionId) {
              void loadChecklist(collectionId, {
                ...checklistFilters,
                status: statusForTab(inventoryTab),
              })
            }
          }}
        />
      ) : null}

      <CreateCollectionDialog
        open={createOpen}
        tree={tree}
        defaultParentId={collection.id}
        busy={formBusy}
        error={formError}
        onBusyChange={setFormBusy}
        onErrorChange={setFormError}
        onClose={() => {
          if (!formBusy) {
            setCreateOpen(false)
            setFormError(null)
          }
        }}
        onCreated={(created) => {
          setCreateOpen(false)
          setFormError(null)
          navigate(`/collections/${created.id}`)
        }}
      />

      <CollectionFormDialog
        open={editOpen}
        title="Edit collection"
        submitLabel="Save changes"
        tree={tree}
        initial={collection}
        excludeId={collection.id}
        busy={formBusy}
        error={formError}
        onClose={() => {
          if (!formBusy) {
            setEditOpen(false)
            setFormError(null)
          }
        }}
        onSubmit={(values) => void handleEditSave(values)}
      />

      {cardSet ? (
        <EditSetDetailsDialog
          open={editSetOpen}
          cardSet={cardSet}
          busy={setActionBusy}
          error={formError}
          onClose={() => {
            if (!setActionBusy) {
              setEditSetOpen(false)
              setFormError(null)
            }
          }}
          onSubmit={(payload) => {
            void (async () => {
              setSetActionBusy(true)
              setFormError(null)
              try {
                await updateCardSet(cardSet.id, payload)
                setEditSetOpen(false)
                setSetActionMessage('Set details saved.')
                await load()
                await refreshCollectionTree?.()
              } catch (err) {
                setFormError(
                  err instanceof ApiError
                    ? err.message
                    : 'Unable to save set details.',
                )
              } finally {
                setSetActionBusy(false)
              }
            })()
          }}
        />
      ) : null}

      {cardSet ? (
        <ChecklistFileImportWizard
          open={fileWizardOpen}
          cardSetId={cardSet.id}
          alreadyImported={Boolean(cardSet.catalog_set_id)}
          onClose={() => setFileWizardOpen(false)}
          onImported={(result) => {
            setSetActionMessage(
              `Set imported · ${result.cards_imported} cards.`,
            )
            setInventoryTab('checklist')
            setFileWizardOpen(false)
            void load()
            void refreshCollectionTree?.()
          }}
        />
      ) : null}

      <ConfirmDialog
        open={pendingDeleteCollection !== null}
        title="Delete collection?"
        message={
          pendingDeleteCollection
            ? `Delete "${pendingDeleteCollection.name}"? Only empty leaf folders can be deleted.`
            : ''
        }
        busy={deleting}
        onCancel={() => {
          if (!deleting) setPendingDeleteCollection(null)
        }}
        onConfirm={() => void handleDeleteCollection()}
      />

      <ConfirmDialog
        open={pendingDeleteCard !== null}
        title="Delete card?"
        message={
          pendingDeleteCard
            ? `Remove ${pendingDeleteCard.player_name} from your inventory?`
            : ''
        }
        busy={deleting}
        onCancel={() => {
          if (!deleting) setPendingDeleteCard(null)
        }}
        onConfirm={() => void handleDeleteCard()}
      />
    </div>
  )
}
