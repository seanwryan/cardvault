import { describe, expect, it } from 'vitest'
import type { Card } from '../types/card'
import { resolveCardImage } from './cardImages'

function makeCard(overrides: Partial<Card> = {}): Card {
  return {
    id: '1',
    sport: 'basketball',
    player_name: 'Test',
    year: 2025,
    manufacturer: 'Topps',
    set_name: 'NBA Hoops',
    card_number: '1',
    team: null,
    parallel: null,
    subset: null,
    quantity: 1,
    rookie_card: false,
    autograph: false,
    memorabilia: false,
    serial_number: null,
    serial_total: null,
    condition: null,
    grading_company: null,
    grade: null,
    purchase_price: null,
    purchase_date: null,
    estimated_value: null,
    storage_location: null,
    notes: null,
    favorite: false,
    for_trade: false,
    for_sale: false,
    wishlist: false,
    image_url: null,
    local_image_path: null,
    local_image_thumb_path: null,
    collection_id: null,
    catalog_provider: null,
    catalog_card_id: null,
    valuation_source: null,
    valuation_updated_at: null,
    valuation_confidence: null,
    valuation_is_manual: false,
    created_at: '',
    updated_at: '',
    ...overrides,
  }
}

describe('resolveCardImage', () => {
  it('prefers local uploads over provider images', () => {
    const resolved = resolveCardImage(
      makeCard({
        image_url: 'https://cdn.example/provider.jpg',
        local_image_path: 'cards/abc.jpg',
        local_image_thumb_path: 'cards/abc_thumb.webp',
      }),
    )
    expect(resolved.source).toBe('local')
    expect(resolved.label).toBe('Local upload')
    expect(resolved.src).toContain('/media/cards/abc.jpg')
  })

  it('falls back to provider image when no local upload exists', () => {
    const resolved = resolveCardImage(
      makeCard({ image_url: 'https://cdn.example/provider.jpg' }),
    )
    expect(resolved.source).toBe('provider')
    expect(resolved.label).toBe('Provider image')
    expect(resolved.src).toBe('https://cdn.example/provider.jpg')
  })

  it('returns null when no image is available', () => {
    expect(resolveCardImage(makeCard()).src).toBeNull()
  })
})
