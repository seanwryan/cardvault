import { Link } from 'react-router-dom'
import { useState, type ReactNode } from 'react'
import type { Card } from '../types/card'
import type { Collection } from '../types/collection'
import type {
  ChecklistItem,
  ChecklistListParams,
  ChecklistStatusFilter,
} from '../types/collectionProgress'
import { buildAddMissingHref } from '../utils/collectionProgress'
import { formatMoney } from '../utils/format'
import { EmptyState } from './EmptyState'
import { ErrorState } from './ErrorState'
import { LoadingState } from './LoadingState'

export type CollectionInventoryTab =
  | 'my-cards'
  | 'checklist'
  | 'missing'
  | 'duplicates'

interface ChecklistBrowserProps {
  collection: Collection
  tab: CollectionInventoryTab
  items: ChecklistItem[]
  total: number
  page: number
  pageSize: number
  filters: ChecklistListParams
  availableFilters?: Record<string, boolean>
  loading: boolean
  error: string | null
  ownedCardsById: Map<string, Card>
  onTabChange: (tab: CollectionInventoryTab) => void
  onFiltersChange: (next: ChecklistListParams) => void
  onPageChange: (page: number) => void
  onRetry: () => void
  onAddCopy?: (item: ChecklistItem) => void
  myCardsContent: ReactNode
}

const PRIMARY_TABS: Array<{ id: 'my-cards' | 'checklist'; label: string }> = [
  { id: 'my-cards', label: 'My Cards' },
  { id: 'checklist', label: 'Checklist' },
]

function statusForTab(tab: CollectionInventoryTab): ChecklistStatusFilter {
  if (tab === 'missing') return 'missing'
  if (tab === 'duplicates') return 'duplicates'
  return 'all'
}

function primaryTab(tab: CollectionInventoryTab): 'my-cards' | 'checklist' {
  return tab === 'my-cards' ? 'my-cards' : 'checklist'
}

function statusFromTab(tab: CollectionInventoryTab): ChecklistStatusFilter {
  return statusForTab(tab)
}

function tabFromStatus(status: ChecklistStatusFilter): CollectionInventoryTab {
  if (status === 'missing') return 'missing'
  if (status === 'duplicates') return 'duplicates'
  return 'checklist'
}

export function ChecklistBrowser({
  collection,
  tab,
  items,
  total,
  page,
  pageSize,
  filters,
  availableFilters = {},
  loading,
  error,
  ownedCardsById,
  onTabChange,
  onFiltersChange,
  onPageChange,
  onRetry,
  onAddCopy,
  myCardsContent,
}: ChecklistBrowserProps) {
  const [moreFilters, setMoreFilters] = useState(false)
  const cardSet = collection.card_set
  const pageCount = Math.max(1, Math.ceil(total / pageSize))
  const activePrimary = primaryTab(tab)
  const checklistStatus = statusFromTab(tab)
  const metadataFlagOptions = (
    [
      ['base', 'Base'],
      ['insert', 'Insert'],
      ['rookie', 'Rookie'],
      ['autograph', 'Autograph'],
      ['memorabilia', 'Memorabilia'],
      ['parallel', 'Parallel'],
      ['numbered', 'Numbered'],
    ] as const
  ).filter(([id]) => availableFilters[id])

  return (
    <section className="checklist-browser" aria-label="Collection inventory">
      <div className="tab-row" role="tablist" aria-label="Inventory views">
        {PRIMARY_TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={activePrimary === item.id}
            className={`tab-row__tab${
              activePrimary === item.id ? ' tab-row__tab--active' : ''
            }`}
            onClick={() =>
              onTabChange(item.id === 'checklist' ? tabFromStatus(checklistStatus) : 'my-cards')
            }
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === 'my-cards' ? (
        myCardsContent
      ) : (
        <>
          <div className="checklist-filters">
            <label>
              <span className="sr-only">Status</span>
              <select
                value={checklistStatus}
                aria-label="Checklist status"
                onChange={(event) => {
                  const next = event.target.value as ChecklistStatusFilter
                  onTabChange(tabFromStatus(next))
                  onFiltersChange({ ...filters, status: next, page: 1 })
                }}
              >
                <option value="all">All checklist</option>
                <option value="missing">Missing</option>
                <option value="duplicates">Duplicates</option>
              </select>
            </label>
            <label>
              <span className="sr-only">Player</span>
              <input
                type="search"
                placeholder="Player"
                value={filters.player ?? ''}
                onChange={(event) =>
                  onFiltersChange({ ...filters, player: event.target.value, page: 1 })
                }
              />
            </label>
            <label>
              <span className="sr-only">Team</span>
              <input
                type="search"
                placeholder="Team"
                value={filters.team ?? ''}
                onChange={(event) =>
                  onFiltersChange({ ...filters, team: event.target.value, page: 1 })
                }
              />
            </label>
            <label>
              <span className="sr-only">Card number</span>
              <input
                type="search"
                placeholder="Card #"
                value={filters.card_number ?? ''}
                onChange={(event) =>
                  onFiltersChange({
                    ...filters,
                    card_number: event.target.value,
                    page: 1,
                  })
                }
              />
            </label>
            <button
              type="button"
              className="button button--ghost button--small"
              onClick={() => setMoreFilters((open) => !open)}
            >
              {moreFilters ? 'Fewer filters' : 'More filters'}
            </button>
          </div>

          {moreFilters ? (
            <div className="checklist-filters checklist-filters--more">
              <label>
                <span className="sr-only">Subset</span>
                <input
                  type="search"
                  placeholder="Subset"
                  value={filters.subset ?? ''}
                  onChange={(event) =>
                    onFiltersChange({ ...filters, subset: event.target.value, page: 1 })
                  }
                />
              </label>
              <label>
                <span className="sr-only">Group</span>
                <select
                  value={filters.group ?? 'all'}
                  onChange={(event) =>
                    onFiltersChange({
                      ...filters,
                      group: event.target.value as ChecklistListParams['group'],
                      page: 1,
                    })
                  }
                >
                  <option value="all">All groups</option>
                  <option value="base">Base</option>
                  <option value="insert">Inserts</option>
                  <option value="parallel">Parallels</option>
                  <option value="other">Other</option>
                </select>
              </label>
              {metadataFlagOptions.length > 0 ? (
                <label>
                  <span className="sr-only">Card type</span>
                  <select
                    value={filters.flag ?? 'all'}
                    aria-label="Card type filter"
                    onChange={(event) =>
                      onFiltersChange({
                        ...filters,
                        flag: event.target.value as ChecklistListParams['flag'],
                        page: 1,
                      })
                    }
                  >
                    <option value="all">All types</option>
                    {metadataFlagOptions.map(([id, label]) => (
                      <option key={id} value={id}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
              ) : null}
            </div>
          ) : null}

          {loading ? <LoadingState message="Loading checklist…" /> : null}
          {error ? (
            <ErrorState title="Checklist unavailable" message={error} onRetry={onRetry} />
          ) : null}

          {!loading && !error && items.length === 0 ? (
            <EmptyState
              title={
                tab === 'missing'
                  ? 'No missing cards'
                  : tab === 'duplicates'
                    ? 'No duplicates'
                    : 'No checklist rows'
              }
              description={
                tab === 'missing'
                  ? 'Every checklist entry in this filter is owned.'
                  : tab === 'duplicates'
                    ? 'No checklist entry has more than one owned copy.'
                    : 'Try adjusting filters.'
              }
            />
          ) : null}

          {!loading && !error && items.length > 0 && tab === 'duplicates' ? (
            <ul className="duplicate-groups">
              {items.map((item) => (
                <li key={item.id ?? item.owned_card_ids.join('-')} className="duplicate-group">
                  <div className="duplicate-group__header">
                    <strong>
                      #{item.card_number} {item.player_name}
                    </strong>
                    <span className="muted">
                      {[item.subset, item.parallel].filter(Boolean).join(' · ') || 'Base'}
                      {' · '}
                      qty {item.owned_quantity}
                    </span>
                  </div>
                  <ul className="duplicate-group__cards">
                    {item.owned_card_ids.map((cardId) => {
                      const card = ownedCardsById.get(cardId)
                      if (!card) {
                        return (
                          <li key={cardId}>
                            <Link to={`/cards/${cardId}`}>View card</Link>
                          </li>
                        )
                      }
                      return (
                        <li key={cardId}>
                          <Link to={`/cards/${cardId}`} className="duplicate-group__card">
                            <span>{card.condition || 'Ungraded raw'}</span>
                            <span>{formatMoney(card.purchase_price)}</span>
                            <span>{formatMoney(card.estimated_value)}</span>
                            <span>{card.storage_location || '—'}</span>
                          </Link>
                        </li>
                      )
                    })}
                  </ul>
                </li>
              ))}
            </ul>
          ) : null}

          {!loading && !error && items.length > 0 && tab !== 'duplicates' ? (
            <div className="table-wrap">
              <table className="data-table checklist-table">
                <thead>
                  <tr>
                    <th scope="col">Status</th>
                    <th scope="col">#</th>
                    <th scope="col">Player</th>
                    <th scope="col">Team</th>
                    <th scope="col">Subset</th>
                    <th scope="col">Parallel</th>
                    <th scope="col">Qty</th>
                    <th scope="col">Image</th>
                    <th scope="col">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => {
                    const viewId = item.owned_card_ids[0]
                    return (
                      <tr key={item.id ?? `${item.card_number}-${item.player_name}`}>
                        <td>
                          <span
                            className={`status-pill status-pill--${item.owned ? 'owned' : 'missing'}`}
                          >
                            {item.owned ? 'Owned' : 'Missing'}
                            {item.ambiguous ? ' · Review' : ''}
                          </span>
                        </td>
                        <td>{item.card_number}</td>
                        <td>{item.player_name}</td>
                        <td>{item.team || '—'}</td>
                        <td>
                          <span>{item.subset || '—'}</span>
                          {item.display_labels && item.display_labels.length > 0 ? (
                            <span className="muted table-subset">
                              {item.display_labels.join(' · ')}
                            </span>
                          ) : null}
                        </td>
                        <td>{item.parallel || '—'}</td>
                        <td>{item.owned_quantity}</td>
                        <td>
                          {item.image_url ? (
                            <img
                              src={item.image_url}
                              alt=""
                              className="checklist-thumb"
                            />
                          ) : (
                            <span className="muted">—</span>
                          )}
                        </td>
                        <td>
                          {item.owned && viewId ? (
                            <Link to={`/cards/${viewId}`} className="text-link">
                              View
                            </Link>
                          ) : onAddCopy && item.id ? (
                            <button
                              type="button"
                              className="text-link"
                              onClick={() => onAddCopy(item)}
                            >
                              Add Copy
                            </button>
                          ) : cardSet && item.id ? (
                            <Link
                              to={buildAddMissingHref({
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
                                playerName: item.player_name,
                                cardNumber: item.card_number,
                                team: item.team,
                                subset: item.subset,
                                parallel: item.parallel,
                                imageUrl: item.image_url,
                                catalogProvider: cardSet.provider || 'cardsight',
                                catalogCardId: item.source_record_id,
                                checklistEntryId: item.id,
                              })}
                              className="text-link"
                            >
                              Add Copy
                            </Link>
                          ) : (
                            <Link to="/cards/new" className="text-link">
                              Add Copy
                            </Link>
                          )}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          ) : null}

          {!loading && !error && total > pageSize ? (
            <div className="pager">
              <button
                type="button"
                className="button button--ghost"
                disabled={page <= 1}
                onClick={() => onPageChange(page - 1)}
              >
                Previous
              </button>
              <span className="muted">
                Page {page} of {pageCount} · {total} rows
              </span>
              <button
                type="button"
                className="button button--ghost"
                disabled={page >= pageCount}
                onClick={() => onPageChange(page + 1)}
              >
                Next
              </button>
            </div>
          ) : null}
        </>
      )}
    </section>
  )
}

export { statusForTab }
