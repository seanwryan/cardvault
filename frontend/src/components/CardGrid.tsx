import { Link } from 'react-router-dom'
import type { Card } from '../types/card'
import { resolveCardImage } from '../utils/cardImages'
import { formatMoney } from '../utils/format'
import type { CardQuickActions } from './CardTable'
import { OverflowMenu } from './OverflowMenu'

interface CardGridProps extends CardQuickActions {
  cards: Card[]
  collectionLabels?: Record<string, string>
  onDelete?: (card: Card) => void
}

export function CardGrid({
  cards,
  collectionLabels = {},
  onDelete,
  onToggleFavorite,
  onToggleForTrade,
  onQuantityChange,
  busyCardIds,
}: CardGridProps) {
  return (
    <div className="card-grid">
      {cards.map((card) => {
        const busy = busyCardIds?.has(card.id) ?? false
        const grading =
          card.grading_company || card.grade
            ? [card.grading_company, card.grade].filter(Boolean).join(' ')
            : null
        const image = resolveCardImage(card)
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
          <article key={card.id} className="card-tile">
            <Link to={`/cards/${card.id}`} className="card-tile__media">
              {image.thumbSrc ? (
                <img src={image.thumbSrc} alt="" loading="lazy" />
              ) : (
                <div className="card-tile__placeholder" aria-hidden="true">
                  <span>No image</span>
                  <span>#{card.card_number}</span>
                </div>
              )}
            </Link>

            <div className="card-tile__body">
              <div className="card-tile__top">
                <div className="card-tile__status">
                  {card.favorite ? (
                    <span className="status-badge status-badge--favorite">Favorite</span>
                  ) : null}
                  {card.for_trade ? (
                    <span className="status-badge status-badge--trade">Trade</span>
                  ) : null}
                </div>
                <OverflowMenu
                  label={`More actions for ${card.player_name}`}
                  items={menuItems}
                />
              </div>

              <h3 className="card-tile__title">
                <Link to={`/cards/${card.id}`}>{card.player_name}</Link>
              </h3>
              <p className="card-tile__meta">
                {card.year} · {card.set_name}
                {card.subset ? ` · ${card.subset}` : ''}
              </p>
              <p className="card-tile__meta">
                #{card.card_number}
                {card.team ? ` · ${card.team}` : ''}
                {` · qty ${card.quantity}`}
              </p>

              <dl className="card-tile__facts">
                <div>
                  <dt>Value</dt>
                  <dd>{formatMoney(card.estimated_value)}</dd>
                </div>
                <div>
                  <dt>Collection</dt>
                  <dd>
                    {card.collection_id ? (
                      <Link to={`/collections/${card.collection_id}`}>
                        {collectionLabels[card.collection_id] ?? 'Collection'}
                      </Link>
                    ) : (
                      'Unfiled'
                    )}
                  </dd>
                </div>
                <div>
                  <dt>Storage</dt>
                  <dd>{card.storage_location ?? '—'}</dd>
                </div>
                {grading ? (
                  <div>
                    <dt>Grade</dt>
                    <dd>{grading}</dd>
                  </div>
                ) : null}
              </dl>
            </div>
          </article>
        )
      })}
    </div>
  )
}
