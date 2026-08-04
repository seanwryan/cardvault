import type { Card, Sport } from '../types/card'
import type { Collection } from '../types/collection'
import { parseMoney } from './format'

export interface DashboardStats {
  uniqueCards: number
  totalQuantity: number
  baseballCards: number
  basketballCards: number
  favoritesCount: number
  forTradeCount: number
  gradedCount: number
  totalPurchaseCost: number
  estimatedValue: number
  gainLoss: number
  recentCards: Card[]
  sportBreakdown: Array<{ sport: Sport; count: number; quantity: number }>
  topPlayers: Array<{ player_name: string; quantity: number; cards: number }>
  collectionCount: number
  unfiledCount: number
  largestCollection: { name: string; direct_card_count: number } | null
}

export function computeDashboardStats(
  cards: Card[],
  collections: Collection[] = [],
): DashboardStats {
  const baseballCards = cards.filter((card) => card.sport === 'baseball').length
  const basketballCards = cards.filter((card) => card.sport === 'basketball').length

  const totalQuantity = cards.reduce((sum, card) => sum + card.quantity, 0)
  const totalPurchaseCost = cards.reduce(
    (sum, card) => sum + parseMoney(card.purchase_price) * card.quantity,
    0,
  )
  const estimatedValue = cards.reduce(
    (sum, card) => sum + parseMoney(card.estimated_value) * card.quantity,
    0,
  )

  const playerMap = new Map<string, { quantity: number; cards: number }>()
  for (const card of cards) {
    const current = playerMap.get(card.player_name) ?? { quantity: 0, cards: 0 }
    current.quantity += card.quantity
    current.cards += 1
    playerMap.set(card.player_name, current)
  }

  const topPlayers = Array.from(playerMap.entries())
    .map(([player_name, stats]) => ({ player_name, ...stats }))
    .sort((a, b) => b.quantity - a.quantity || b.cards - a.cards)
    .slice(0, 5)

  const recentCards = [...cards]
    .sort(
      (a, b) =>
        new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
    )
    .slice(0, 5)

  const sportBreakdown: DashboardStats['sportBreakdown'] = [
    {
      sport: 'baseball',
      count: baseballCards,
      quantity: cards
        .filter((card) => card.sport === 'baseball')
        .reduce((sum, card) => sum + card.quantity, 0),
    },
    {
      sport: 'basketball',
      count: basketballCards,
      quantity: cards
        .filter((card) => card.sport === 'basketball')
        .reduce((sum, card) => sum + card.quantity, 0),
    },
  ]

  const largest = [...collections].sort(
    (a, b) => b.direct_card_count - a.direct_card_count,
  )[0]

  return {
    uniqueCards: cards.length,
    totalQuantity,
    baseballCards,
    basketballCards,
    favoritesCount: cards.filter((card) => card.favorite).length,
    forTradeCount: cards.filter((card) => card.for_trade).length,
    gradedCount: cards.filter(
      (card) => Boolean(card.grading_company) || Boolean(card.grade),
    ).length,
    totalPurchaseCost,
    estimatedValue,
    gainLoss: estimatedValue - totalPurchaseCost,
    recentCards,
    sportBreakdown,
    topPlayers,
    collectionCount: collections.length,
    unfiledCount: cards.filter((card) => !card.collection_id).length,
    largestCollection: largest
      ? { name: largest.name, direct_card_count: largest.direct_card_count }
      : null,
  }
}
