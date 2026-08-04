import { describe, expect, it, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { AddCopyDialog } from './AddCopyDialog'

const createFastEntry = vi.fn()
const listEntryVariants = vi.fn()

vi.mock('../api/collections', () => ({
  createFastEntry: (...args: unknown[]) => createFastEntry(...args),
}))

vi.mock('../api/cardSets', () => ({
  listEntryVariants: (...args: unknown[]) => listEntryVariants(...args),
}))

describe('AddCopyDialog', () => {
  beforeEach(() => {
    createFastEntry.mockReset()
    listEntryVariants.mockReset()
    listEntryVariants.mockResolvedValue({
      card_set_id: 'set-1',
      checklist_group_id: 'grp-jam',
      count: 3,
      items: [
        {
          id: 'v-std',
          name: 'Standard',
          serial_limit: null,
          one_of_one: false,
          is_standard: true,
          sort_order: 0,
        },
        {
          id: 'v1',
          name: 'Green Hoops',
          serial_limit: null,
          one_of_one: false,
          is_standard: false,
          sort_order: 1,
        },
        {
          id: 'v2',
          name: 'Light Burst Purple',
          serial_limit: 99,
          one_of_one: false,
          is_standard: false,
          sort_order: 2,
        },
      ],
    })
    createFastEntry.mockResolvedValue({
      action: 'created',
      card_id: 'card-1',
      checklist_entry_id: 'chk-1',
      card_number: 'JP-13',
      player_name: 'Ace Bailey',
      quantity: 1,
      confirmation: 'Added',
      progress: {},
      unique_owned_count: 1,
      total_owned_copies: 1,
      missing_count: 0,
    })
  })

  it('shows group-specific variants only', async () => {
    const onAdded = vi.fn()
    const onClose = vi.fn()
    render(
      <AddCopyDialog
        open
        collectionId="col-1"
        cardSetId="set-1"
        identity={{
          checklistEntryId: 'chk-1',
          playerName: 'Ace Bailey',
          cardNumber: 'JP-13',
          subset: 'Jam Packed',
          team: 'Utah Jazz',
        }}
        onClose={onClose}
        onAdded={onAdded}
      />,
    )

    expect(screen.getByText('Ace Bailey')).toBeTruthy()
    expect(screen.getByText(/#JP-13 · Jam Packed · Utah Jazz/)).toBeTruthy()
    expect(screen.getByText('Variant')).toBeTruthy()
    expect(screen.queryByText('Condition')).toBeNull()

    await screen.findByRole('option', { name: /Green Hoops/ })
    expect(screen.queryByRole('option', { name: /Rainbow/ })).toBeNull()
    expect(listEntryVariants).toHaveBeenCalledWith('set-1', 'chk-1')

    fireEvent.change(screen.getByRole('combobox'), {
      target: { value: 'v2' },
    })
    expect(await screen.findByText('99')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Serial number'), {
      target: { value: '12' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Add Card' }))

    await waitFor(() =>
      expect(createFastEntry).toHaveBeenCalledWith('col-1', {
        checklist_entry_id: 'chk-1',
        duplicate_behavior: 'separate_copy',
        parallel: 'Light Burst Purple',
        checklist_variant_id: 'v2',
        serial_number: 12,
        serial_total: 99,
      }),
    )
    expect(onAdded).toHaveBeenCalled()
    expect(onClose).toHaveBeenCalled()
  })
})
