import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { ChecklistFileImportWizard } from '../components/ChecklistFileImportWizard'
import {
  detectedSetTitle,
  mappingIsValid,
  shouldOpenAdvanced,
} from '../types/checklistFile'

const previewChecklistFile = vi.fn()
const previewCombinedImport = vi.fn()
const confirmCombinedImport = vi.fn()

vi.mock('../api/cardSets', () => ({
  previewChecklistFile: (...args: unknown[]) => previewChecklistFile(...args),
  previewChecklistFileSheet: vi.fn(),
  previewCombinedImport: (...args: unknown[]) => previewCombinedImport(...args),
  confirmCombinedImport: (...args: unknown[]) => confirmCombinedImport(...args),
}))

describe('smart checklist helpers', () => {
  it('requires card number or player mapping in advanced mode', () => {
    expect(mappingIsValid({})).toBe(false)
    expect(mappingIsValid({ player_name: 'Athlete' })).toBe(true)
  })

  it('opens advanced only for low confidence', () => {
    expect(shouldOpenAdvanced({ confidence: 'high', requires_user_input: false })).toBe(
      false,
    )
    expect(shouldOpenAdvanced({ confidence: 'low', requires_user_input: true })).toBe(
      true,
    )
  })

  it('builds a readable set title from metadata', () => {
    expect(
      detectedSetTitle({
        detected_metadata: {
          year: '2025-26',
          manufacturer: 'Topps',
          brand: 'NBA Hoops',
          sport: 'Basketball',
        },
      }),
    ).toBe('2025-26 Topps NBA Hoops Basketball')
  })
})

const checklistPreview = {
  import_token: 'tok-1',
  file_name: '2025-26 Topps NBA Hoops Checklist.xlsx',
  selected_sheet: 'Checklist',
  detected_header_row: 0,
  detected_columns: ['Number', 'Player'],
  suggested_column_mapping: { card_number: 'Number', player_name: 'Player' },
  sample_rows: [],
  warnings: [],
  analysis: {
    confidence: 'high',
    unique_row_count: 1234,
    detected_metadata: {
      year: '2025-26',
      manufacturer: 'Topps',
      brand: 'NBA Hoops',
    },
  },
}

describe('ChecklistFileImportWizard combined upload flow', () => {
  beforeEach(() => {
    previewChecklistFile.mockReset()
    previewCombinedImport.mockReset()
    confirmCombinedImport.mockReset()
    previewChecklistFile.mockResolvedValue(checklistPreview)
  })

  afterEach(() => {
    cleanup()
  })

  it('starts on Upload Checklist with Import Set branding', () => {
    render(
      <ChecklistFileImportWizard
        open
        cardSetId="set-1"
        alreadyImported={false}
        onClose={() => undefined}
        onImported={() => undefined}
      />,
    )
    expect(screen.getByRole('heading', { name: 'Import Set' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Upload Checklist' })).toBeTruthy()
    expect(screen.getByText('Upload Master Card List')).toBeTruthy()
  })

  it('keeps the checklist File and analyzes with FormData fields', async () => {
    previewCombinedImport.mockResolvedValue({
      checklist_entries_found: 15,
      checklist_groups_found: 5,
      master_list_groups_matched: 5,
      variant_definitions_found: 20,
      groups_needing_review: 0,
      warnings: [],
      master_list_present: true,
      status: 'Analysis complete',
      import_token: 'tok-2',
      groups: [],
      auto_accepted_groups: [
        {
          master_group_name: 'Jam Packed',
          category: 'insert',
          xlsx_group_name: 'Jam Packed',
          confidence: 'exact',
          status: 'Matched',
          variant_count: 3,
          has_standard: true,
          variants: [],
        },
        {
          master_group_name: 'Finals Pursuit',
          category: 'insert',
          xlsx_group_name: 'Finals Pursuit',
          confidence: 'exact',
          status: 'Matched',
          variant_count: 7,
          has_standard: false,
          variants: [
            {
              name: 'First Round',
              variant_type: 'version',
              serial_limit: null,
              one_of_one: false,
              is_standard: false,
            },
          ],
        },
      ],
      ignored_line_count: 8,
      ignored_diagnostics: [
        {
          line_number: 3,
          raw_line:
            'Here’s the full 2025-26 Topps NBA Hoops checklist in one easy-to-scroll spot.',
          classification: 'introductory_prose',
          reason: 'introductory_prose',
        },
        {
          line_number: 14,
          raw_line: 'Base: #s 1-260',
          classification: 'range_description',
          reason: 'range_description (metadata only)',
        },
        {
          line_number: 42,
          raw_line: 'Hobby – 1:74; Jumbo – 1:18',
          classification: 'odds_line',
          reason: 'odds metadata (not a group)',
        },
      ],
      xlsx_groups: [],
    })

    render(
      <ChecklistFileImportWizard
        open
        cardSetId="set-1"
        alreadyImported={false}
        onClose={() => undefined}
        onImported={() => undefined}
      />,
    )

    const checklist = new File(['xlsx'], '2025-26 Topps NBA Hoops Checklist.xlsx', {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    })
    fireEvent.change(screen.getByLabelText('Upload checklist xlsx'), {
      target: { files: [checklist] },
    })
    await screen.findByRole('heading', { name: 'Upload Master Card List' })
    expect(screen.getByText(/Checklist ready/i)).toBeTruthy()

    const master = new File(
      ['Jam Packed\n15 cards\n\nParallels\nGreen Hoops\n'],
      '2025-26 Topps NBA Hoops Master Card List.txt',
      { type: 'text/plain' },
    )
    fireEvent.change(screen.getByLabelText('Upload master card list txt'), {
      target: { files: [master] },
    })

    fireEvent.click(screen.getByRole('button', { name: 'Analyze Both Sources' }))

    await screen.findByText('Analyzing checklist and master list...')
    await screen.findByRole('heading', { name: 'Review Matches' })
    expect(screen.getByText(/Analysis complete/i)).toBeTruthy()
    expect(screen.queryByRole('alert')).toBeNull()
    // Exact/high matches are auto-accepted — shown in summary, not review list
    expect(screen.getByText(/Auto-accepted/i)).toBeTruthy()
    expect(screen.getByText(/Jam Packed/)).toBeTruthy()
    expect(screen.getByText(/Finals Pursuit/)).toBeTruthy()
    expect(screen.getByText(/No group matches need review/i)).toBeTruthy()
    // Fake groups must not appear as review rows (before opening diagnostics)
    expect(screen.queryByRole('heading', { name: /Here’s the full/i })).toBeNull()
    expect(
      screen.queryByText((_content, node) => {
        const text = node?.textContent || ''
        return (
          node?.tagName === 'STRONG' &&
          (text.includes('Here’s the full') ||
            text.includes('Hobby – 1:74') ||
            text.includes('Base: #s 1-260'))
        )
      }),
    ).toBeNull()
    expect(screen.getByText(/Ignored source lines: 8/i)).toBeTruthy()
    // Diagnostics are collapsed by default — open to audit
    fireEvent.click(screen.getByText(/View parser diagnostics/i))
    expect(screen.getByText(/Line 3 — introductory prose/i)).toBeTruthy()
    expect(screen.getByText(/Line 14 — range description/i)).toBeTruthy()
    expect(screen.getByText(/Line 42 — odds line/i)).toBeTruthy()

    expect(previewCombinedImport).toHaveBeenCalledTimes(1)
    const [, options] = previewCombinedImport.mock.calls[0]
    expect(options.checklistFile).toBe(checklist)
    expect(options.masterListFile).toBe(master)
    expect(options.checklistFile.name).toContain('Checklist.xlsx')
  })

  it('clears a stale connection error after a successful analyze', async () => {
    const { ApiError } = await import('../api/client')
    previewCombinedImport
      .mockRejectedValueOnce(
        new ApiError(
          0,
          'Could not connect to the CardVault API. Make sure the backend is running on port 8000.',
        ),
      )
      .mockResolvedValueOnce({
        checklist_entries_found: 1,
        checklist_groups_found: 1,
        master_list_groups_matched: 1,
        variant_definitions_found: 1,
        groups_needing_review: 0,
        warnings: [],
        master_list_present: true,
        status: 'Analysis complete',
        groups: [],
        auto_accepted_groups: [
          {
            master_group_name: 'Base Set',
            category: 'base',
            xlsx_group_name: 'Base Set',
            confidence: 'exact',
            status: 'Matched',
            variant_count: 2,
            has_standard: true,
            variants: [],
          },
        ],
        xlsx_groups: [],
      })

    render(
      <ChecklistFileImportWizard
        open
        cardSetId="set-1"
        alreadyImported={false}
        onClose={() => undefined}
        onImported={() => undefined}
      />,
    )
    fireEvent.change(screen.getByLabelText('Upload checklist xlsx'), {
      target: {
        files: [
          new File(['x'], 'checklist.xlsx', {
            type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
          }),
        ],
      },
    })
    await screen.findByRole('heading', { name: 'Upload Master Card List' })
    fireEvent.change(screen.getByLabelText('Paste master card list text'), {
      target: { value: 'Base Set\nParallels\nRainbow\n' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Analyze Both Sources' }))
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toMatch(/Could not connect/i)
    })
    fireEvent.click(screen.getByRole('button', { name: 'Analyze Both Sources' }))
    await screen.findByRole('heading', { name: 'Review Matches' })
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.getByText(/Analysis complete/i)).toBeTruthy()
  })

  it('analyzes pasted master-list text', async () => {
    previewCombinedImport.mockResolvedValue({
      checklist_entries_found: 1,
      checklist_groups_found: 1,
      master_list_groups_matched: 1,
      variant_definitions_found: 1,
      groups_needing_review: 0,
      warnings: [],
      master_list_present: true,
      status: 'Analysis complete',
      groups: [],
      xlsx_groups: [],
    })

    render(
      <ChecklistFileImportWizard
        open
        cardSetId="set-1"
        alreadyImported={false}
        onClose={() => undefined}
        onImported={() => undefined}
      />,
    )
    fireEvent.change(screen.getByLabelText('Upload checklist xlsx'), {
      target: {
        files: [new File(['x'], 'checklist.xlsx', { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })],
      },
    })
    await screen.findByRole('heading', { name: 'Upload Master Card List' })
    fireEvent.change(screen.getByLabelText('Paste master card list text'), {
      target: { value: 'Base Set\nParallels\nRainbow\n' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Analyze Both Sources' }))
    await screen.findByRole('heading', { name: 'Review Matches' })
    expect(previewCombinedImport.mock.calls[0][1].masterListText).toContain('Rainbow')
  })

  it('blocks double-click while analyzing', async () => {
    let resolvePreview: (value: unknown) => void = () => undefined
    previewCombinedImport.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolvePreview = resolve
        }),
    )

    render(
      <ChecklistFileImportWizard
        open
        cardSetId="set-1"
        alreadyImported={false}
        onClose={() => undefined}
        onImported={() => undefined}
      />,
    )
    fireEvent.change(screen.getByLabelText('Upload checklist xlsx'), {
      target: {
        files: [
          new File(['x'], 'checklist.xlsx', {
            type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
          }),
        ],
      },
    })
    await screen.findByRole('heading', { name: 'Upload Master Card List' })
    fireEvent.change(screen.getByLabelText('Paste master card list text'), {
      target: { value: 'Base Set\nParallels\nRainbow\n' },
    })

    const analyze = screen.getByRole('button', { name: 'Analyze Both Sources' })
    fireEvent.click(analyze)
    fireEvent.click(analyze)
    expect(previewCombinedImport).toHaveBeenCalledTimes(1)
    resolvePreview({
      checklist_entries_found: 1,
      checklist_groups_found: 1,
      master_list_groups_matched: 1,
      variant_definitions_found: 1,
      groups_needing_review: 0,
      warnings: [],
      master_list_present: true,
      status: 'Analysis complete',
      groups: [],
      xlsx_groups: [],
    })
    await screen.findByRole('heading', { name: 'Review Matches' })
  })

  it('displays analysis failure message', async () => {
    const { ApiError } = await import('../api/client')
    previewCombinedImport.mockRejectedValue(
      new ApiError(400, 'The master list could not be parsed near “Hoops Rookie Signatures”.'),
    )

    render(
      <ChecklistFileImportWizard
        open
        cardSetId="set-1"
        alreadyImported={false}
        onClose={() => undefined}
        onImported={() => undefined}
      />,
    )
    fireEvent.change(screen.getByLabelText('Upload checklist xlsx'), {
      target: {
        files: [new File(['x'], 'checklist.xlsx', { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })],
      },
    })
    await screen.findByRole('heading', { name: 'Upload Master Card List' })
    fireEvent.change(screen.getByLabelText('Paste master card list text'), {
      target: { value: 'Base Set\nParallels\nRainbow\n' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Analyze Both Sources' }))

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toMatch(/Analysis failed/i)
      expect(screen.getByRole('alert').textContent).toMatch(/Hoops Rookie Signatures/i)
    })
    expect(screen.queryByRole('heading', { name: 'Review Matches' })).toBeNull()
  })

  it('skips master list and analyzes checklist only', async () => {
    previewCombinedImport.mockResolvedValue({
      checklist_entries_found: 10,
      checklist_groups_found: 1,
      master_list_groups_matched: 0,
      variant_definitions_found: 0,
      groups_needing_review: 0,
      warnings: [],
      master_list_present: false,
      status: 'Analysis complete',
      groups: [],
      xlsx_groups: [],
    })

    render(
      <ChecklistFileImportWizard
        open
        cardSetId="set-1"
        alreadyImported={false}
        onClose={() => undefined}
        onImported={() => undefined}
      />,
    )
    fireEvent.change(screen.getByLabelText('Upload checklist xlsx'), {
      target: {
        files: [new File(['x'], 'checklist.xlsx', { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })],
      },
    })
    await screen.findByRole('heading', { name: 'Upload Master Card List' })
    fireEvent.click(screen.getByRole('button', { name: 'Skip master list' }))
    await screen.findByRole('heading', { name: 'Review Matches' })
    expect(previewCombinedImport).toHaveBeenCalledTimes(1)
    const [, options] = previewCombinedImport.mock.calls[0]
    expect(options.checklistFile).toBeTruthy()
    expect(options.masterListFile).toBeFalsy()
    expect(options.masterListText).toBeFalsy()
  })

  it('displays network failure when API is unreachable', async () => {
    const { ApiError } = await import('../api/client')
    previewCombinedImport.mockRejectedValue(
      new ApiError(
        0,
        'Could not connect to the CardVault API. Make sure the backend is running on port 8000.',
      ),
    )

    render(
      <ChecklistFileImportWizard
        open
        cardSetId="set-1"
        alreadyImported={false}
        onClose={() => undefined}
        onImported={() => undefined}
      />,
    )
    fireEvent.change(screen.getByLabelText('Upload checklist xlsx'), {
      target: {
        files: [
          new File(['x'], 'checklist.xlsx', {
            type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
          }),
        ],
      },
    })
    await screen.findByRole('heading', { name: 'Upload Master Card List' })
    fireEvent.change(screen.getByLabelText('Paste master card list text'), {
      target: { value: 'Base Set\nParallels\nRainbow\n' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Analyze Both Sources' }))

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toMatch(
        /Could not connect to the CardVault API/i,
      )
      expect(screen.getByRole('alert').textContent).toMatch(/port 8000/i)
    })
  })
})
