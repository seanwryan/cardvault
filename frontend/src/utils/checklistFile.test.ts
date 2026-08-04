import { describe, expect, it } from 'vitest'
import {
  formatChecklistSourceLabel,
  mappingIsValid,
  shouldOpenAdvanced,
} from '../types/checklistFile'

describe('checklist file helpers', () => {
  it('requires card number or player mapping', () => {
    expect(mappingIsValid({})).toBe(false)
    expect(mappingIsValid({ player_name: 'Athlete' })).toBe(true)
    expect(mappingIsValid({ card_number: 'Card #' })).toBe(true)
  })

  it('formats uploaded file provenance for the UI', () => {
    const label = formatChecklistSourceLabel({
      sourceType: 'file',
      fileName: '2025-26 Topps NBA Hoops Checklist.xlsx',
      importedAt: '2026-07-29T12:00:00Z',
      cardCount: 971,
    })
    expect(label).toContain('Uploaded file: 2025-26 Topps NBA Hoops Checklist.xlsx')
    expect(label).toContain('971 cards')
  })

  it('keeps advanced mode for low-confidence only', () => {
    expect(shouldOpenAdvanced({ confidence: 'high' })).toBe(false)
    expect(shouldOpenAdvanced({ confidence: 'medium' })).toBe(false)
    expect(shouldOpenAdvanced({ confidence: 'low' })).toBe(true)
  })
})
