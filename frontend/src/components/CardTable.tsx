import { Link } from 'react-router-dom'
import type { Card } from '../types/card'
import { formatMoney } from '../utils/format'
import { OverflowMenu } from './OverflowMenu'
import { SportBadge } from './SportBadge'

export interface CardQuickActions {
  onToggleFavorite?: (card: Card) => void
  onToggleForTrade?: (card: Card) => void
  onQuantityChange?: (card: Card, delta: number) => void
  busyCardIds?: Set<string>
}

interface CardTableProps extends CardQuickActions {
  cards: Card[]
  onDelete?: (card: Card) => void
  showCollection?: boolean
  collectionLabels?: Record<string, string>
  showStatusColumns?: boolean
}

export function CardTable({
  cards,
  onDelete,
  showCollection = false,
  collectionLabels = {},
  showStatusColumns = true,
  onToggleFavorite,
  onToggleForTrade,
  onQuantityChange,
  busyCardIds,
}: CardTableProps) {
  return (
    <div className="table-wrap">
      <table className="data-table">
        <thead>
          <tr>
            <th>Player</th>
            <th>Year</th>
            <th>Sport</th>
            <th>Set</th>
            <th>Number</th>
            <th>Team</th>
            <th>Qty</th>
            {showStatusColumns ? <th>Status</th> : null}
            <th>Est. value</th>
            <th>Storage</th>
            {showCollection ? <th>Collection</th> : null}
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {cards.map((card) => {
            const busy = busyCardIds?.has(card.id) ?? false
            const menuItems = [
              onToggleFavorite
                ? {
                    id: 'favorite',
                    label: card.favorite ? 'Unfavorite' : 'Favorite',
                    disabled: busy,
                    onSelect: () => onToggleFavorite(card),
                  }
                : null,
              onToggleForTrade
                ? {
                    id: 'trade',
                    label: card.for_trade ? 'Remove from trade' : 'Mark for trade',
                    disabled: busy,
                    onSelect: () => onToggleForTrade(card),
                  }
                : null,
              onQuantityChange
                ? {
                    id: 'qty-up',
                    label: 'Increase quantity',
                    disabled: busy,
                    onSelect: () => onQuantityChange(card, 1),
                  }
                : null,
              onQuantityChange
                ? {
                    id: 'qty-down',
                    label: 'Decrease quantity',
                    disabled: busy || card.quantity <= 1,
                    onSelect: () => onQuantityChange(card, -1),
                  }
                : null,
              onDelete
                ? {
                    id: 'delete',
                    label: 'Delete',
                    danger: true,
                    disabled: busy,
                    onSelect: () => onDelete(card),
                  }
                : null,
            ].filter(Boolean) as Array<{
              id: string
              label: string
              onSelect: () => void
              danger?: boolean
              disabled?: boolean
            }>

            return (
              <tr key={card.id}>
                <td>
                  <Link to={`/cards/${card.id}`} className="table-link">
                    {card.player_name}
                  </Link>
                  {card.rookie_card ? <span className="chip chip--rookie">RC</span> : null}
                  {card.subset ? (
                    <span className="table-subset muted">{card.subset}</span>
                  ) : null}
                </td>
                <td>{card.year}</td>
                <td>
                  <SportBadge sport={card.sport} />
                </td>
                <td>{card.set_name}</td>
                <td>#{card.card_number}</td>
                <td>{card.team ?? '—'}</td>
                <td>{card.quantity}</td>
                {showStatusColumns ? (
                  <td>
                    <div className="status-badges">
                      {card.favorite ? (
                        <span className="status-badge status-badge--favorite">Favorite</span>
                      ) : null}
                      {card.for_trade ? (
                        <span className="status-badge status-badge--trade">Trade</span>
                      ) : null}
                      {!card.favorite && !card.for_trade ? (
                        <span className="muted">—</span>
                      ) : null}
                    </div>
                  </td>
                ) : null}
                <td>{formatMoney(card.estimated_value)}</td>
                <td>{card.storage_location ?? '—'}</td>
                {showCollection ? (
                  <td>
                    {card.collection_id ? (
                      <Link to={`/collections/${card.collection_id}`}>
                        {collectionLabels[card.collection_id] ?? 'Collection'}
                      </Link>
                    ) : (
                      'Unfiled'
                    )}
                  </td>
                ) : null}
                <td>
                  <div className="table-actions">
                    <Link to={`/cards/${card.id}`} className="text-link">
                      View
                    </Link>
                    <OverflowMenu
                      label={`More actions for ${card.player_name}`}
                      items={menuItems}
                    />
                  </div>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
