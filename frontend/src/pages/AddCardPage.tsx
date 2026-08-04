import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { createCard } from '../api/cards'
import { getCatalogValuation, searchCatalog } from '../api/catalog'
import { listParallelDefinitions, searchCardSetCards } from '../api/cardSets'
import { getCollection, getCollectionTree, suggestChecklistMatch } from '../api/collections'
import { ApiError } from '../api/client'
import { AddCopyDialog } from '../components/AddCopyDialog'
import type { ParallelDefinition } from '../types/parallelDefinition'
import {
  PARALLEL_STANDARD_VALUE,
  PARALLEL_UNKNOWN_VALUE,
} from '../types/parallelDefinition'
import { PageHeader } from '../components/PageHeader'
import { SportBadge } from '../components/SportBadge'
import { StatusMessage } from '../components/StatusMessage'
import type { CardCreate, Sport } from '../types/card'
import { CARD_CONDITIONS, CARD_CONDITION_LABELS } from '../types/card'
import type { CatalogCard, ValuationResponse } from '../types/catalog'
import type { CollectionTreeNode } from '../types/collection'
import { mediaUrl, uploadCardImage } from '../api/media'
import {
  applyCatalogAutofill,
  catalogResultHasImage,
  parseYearForSubmit,
  prefillFromLinkedSet,
  type AutofillField,
} from '../utils/cardAutofill'
import {
  buildCatalogSearchQuery,
  CARD_NUMBER_UNAVAILABLE_MSG,
  displayCardNumber,
  displayManufacturer,
  displayOptional,
  displaySetName,
  displayYear,
  FROM_THIS_SET_LABEL,
  isSetBackedAddContext,
  mergeCatalogSearchResults,
  partitionRankedResults,
  rankCatalogResults,
  releaseSearchEligible,
  setContextFromCollection,
  setContextLabel,
  type RankedCatalogCard,
  type SetBackedAddContext,
} from '../utils/catalogAddSearch'
import {
  catalogSubmitCacheKey,
} from '../utils/queryNormalize'
import { flattenCollectionTree } from '../utils/collections'
import { useDebouncedValue } from '../utils/debounce'
import { formatDate, formatMoney } from '../utils/format'
import { recordSessionCardAdded } from '../utils/usageSession'

type EntryMode = 'search' | 'manual'

interface FormState {
  sport: Sport
  player_name: string
  year: string
  manufacturer: string
  set_name: string
  subset: string
  card_number: string
  team: string
  parallel: string
  quantity: string
  rookie_card: boolean
  autograph: boolean
  memorabilia: boolean
  serial_number: string
  serial_total: string
  condition: string
  grading_company: string
  grade: string
  purchase_price: string
  purchase_date: string
  estimated_value: string
  storage_location: string
  notes: string
  favorite: boolean
  for_trade: boolean
  for_sale: boolean
  wishlist: boolean
  image_url: string
  local_image_path: string
  local_image_thumb_path: string
  local_image_preview: string
  collection_id: string
  catalog_provider: string
  catalog_card_id: string
  checklist_entry_id: string
  valuation_source: string
  valuation_updated_at: string
  valuation_confidence: string
  valuation_is_manual: boolean
}

const initialForm: FormState = {
  sport: 'baseball',
  player_name: '',
  year: '',
  manufacturer: '',
  set_name: '',
  subset: '',
  card_number: '',
  team: '',
  parallel: '',
  quantity: '1',
  rookie_card: false,
  autograph: false,
  memorabilia: false,
  serial_number: '',
  serial_total: '',
  condition: '',
  grading_company: '',
  grade: '',
  purchase_price: '',
  purchase_date: '',
  estimated_value: '',
  storage_location: '',
  notes: '',
  favorite: false,
  for_trade: false,
  for_sale: false,
  wishlist: false,
  image_url: '',
  local_image_path: '',
  local_image_thumb_path: '',
  local_image_preview: '',
  collection_id: '',
  catalog_provider: '',
  catalog_card_id: '',
  checklist_entry_id: '',
  valuation_source: '',
  valuation_updated_at: '',
  valuation_confidence: '',
  valuation_is_manual: false,
}

function emptyToNull(value: string): string | null {
  const trimmed = value.trim()
  return trimmed === '' ? null : trimmed
}

function parseOptionalNumber(value: string): number | null {
  const trimmed = value.trim()
  if (!trimmed) return null
  return Number(trimmed)
}

function Section({
  title,
  defaultOpen = true,
  children,
}: {
  title: string
  defaultOpen?: boolean
  children: ReactNode
}) {
  return (
    <details className="form-section" open={defaultOpen}>
      <summary>{title}</summary>
      <div className="form-section__body">{children}</div>
    </details>
  )
}

function parseSportParam(value: string | null): Sport | null {
  if (value === 'baseball' || value === 'basketball') return value
  return null
}

export function AddCardPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const presetCollectionId = searchParams.get('collection_id') ?? ''
  const presetYear = searchParams.get('year') ?? ''
  const presetManufacturer = searchParams.get('manufacturer') ?? ''
  const presetSetName = searchParams.get('set_name') ?? ''
  const presetSport = parseSportParam(searchParams.get('sport'))
  const presetCollectionName = searchParams.get('collection_name') ?? ''
  const presetBrand = searchParams.get('brand') ?? ''
  const presetReleaseName = searchParams.get('release_name') ?? ''
  const presetSetDisplayName = searchParams.get('set_display_name') ?? ''
  const presetProviderReleaseId = searchParams.get('provider_release_id') ?? ''
  const presetProviderSetId = searchParams.get('provider_set_id') ?? ''
  const fromChecklist = searchParams.get('from_checklist') === '1'
  const presetPlayerName = searchParams.get('player_name') ?? ''
  const presetCardNumber = searchParams.get('card_number') ?? ''
  const presetTeam = searchParams.get('team') ?? ''
  const presetSubset = searchParams.get('subset') ?? ''
  const presetParallel = searchParams.get('parallel') ?? ''
  const presetImageUrl = searchParams.get('image_url') ?? ''
  const presetCatalogProvider = searchParams.get('catalog_provider') ?? ''
  const presetCatalogCardId = searchParams.get('catalog_card_id') ?? ''
  const presetChecklistEntryId = searchParams.get('checklist_entry_id') ?? ''

  const initialSetContext = useMemo((): SetBackedAddContext | null => {
    if (!presetCollectionId) return null
    if (
      !presetSetName &&
      !presetSetDisplayName &&
      !presetReleaseName &&
      !presetYear
    ) {
      return null
    }
    return {
      collectionId: presetCollectionId,
      collectionName: presetCollectionName || 'Collection',
      cardSetId: null,
      setDisplayName:
        presetSetDisplayName ||
        presetReleaseName ||
        presetSetName ||
        'Current set',
      year: presetYear || null,
      manufacturer: presetManufacturer || null,
      brand: presetBrand || null,
      setName: presetSetName || null,
      releaseName: presetReleaseName || null,
      sport: presetSport,
      providerReleaseId: presetProviderReleaseId || null,
      providerSetId: presetProviderSetId || null,
    }
  }, [
    presetCollectionId,
    presetCollectionName,
    presetSetDisplayName,
    presetReleaseName,
    presetSetName,
    presetYear,
    presetManufacturer,
    presetBrand,
    presetSport,
    presetProviderReleaseId,
    presetProviderSetId,
  ])

  const [mode, setMode] = useState<EntryMode>(fromChecklist ? 'manual' : 'search')
  const [form, setForm] = useState<FormState>(() => ({
    ...initialForm,
    collection_id: presetCollectionId,
    year: presetYear,
    manufacturer: presetManufacturer,
    set_name: presetSetName,
    sport: presetSport ?? initialForm.sport,
    player_name: presetPlayerName,
    card_number: presetCardNumber,
    team: presetTeam,
    subset: presetSubset,
    parallel: presetParallel,
    image_url: presetImageUrl,
    catalog_provider: presetCatalogProvider,
    catalog_card_id: presetCatalogCardId,
    checklist_entry_id: presetChecklistEntryId,
  }))
  const [catalogFilled, setCatalogFilled] = useState(false)
  const [selectedCatalog, setSelectedCatalog] = useState<CatalogCard | null>(null)
  const [possibleMatch, setPossibleMatch] = useState<{
    checklist_entry_id: string
    card_number: string
    player_name: string
    subset?: string | null
    team?: string | null
  } | null>(null)
  const [tree, setTree] = useState<CollectionTreeNode[]>([])
  const [setContext, setSetContext] = useState<SetBackedAddContext | null>(
    initialSetContext,
  )
  const [parallelDefinitions, setParallelDefinitions] = useState<
    ParallelDefinition[]
  >([])
  const [parallelSelect, setParallelSelect] = useState(() => {
    if (!presetParallel) return PARALLEL_STANDARD_VALUE
    return presetParallel
  })
  const [unknownParallel, setUnknownParallel] = useState('')
  const [dirtyFields, setDirtyFields] = useState<Set<AutofillField>>(new Set())
  const [imageUploading, setImageUploading] = useState(false)
  const [imageUploadError, setImageUploadError] = useState<string | null>(null)

  const [searchQuery, setSearchQuery] = useState('')
  const [playerFilter, setPlayerFilter] = useState('')
  const [cardNumberFilter, setCardNumberFilter] = useState('')
  const [showAdvancedSearch, setShowAdvancedSearch] = useState(false)
  const debouncedFreeText = useDebouncedValue(searchQuery.trim(), 350)
  const debouncedPlayer = useDebouncedValue(playerFilter.trim(), 350)
  const debouncedCardNumber = useDebouncedValue(cardNumberFilter.trim(), 350)
  const [searchLoading, setSearchLoading] = useState(false)
  const [localLoading, setLocalLoading] = useState(false)
  const [searchError, setSearchError] = useState<string | null>(null)
  const [searchWarning, setSearchWarning] = useState<string | null>(null)
  const [searchResults, setSearchResults] = useState<CatalogCard[]>([])
  const [localResults, setLocalResults] = useState<CatalogCard[]>([])
  const submittedExternalCacheRef = useRef<Map<string, CatalogCard[]>>(new Map())
  const searchRequestSerialRef = useRef(0)
  const [, setLastSubmittedKey] = useState('')

  const [valuation, setValuation] = useState<ValuationResponse | null>(null)
  const [valuationLoading, setValuationLoading] = useState(false)
  const [valuationError, setValuationError] = useState<string | null>(null)

  const [clientError, setClientError] = useState<string | null>(null)
  const [apiError, setApiError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const ownershipFormRef = useRef<HTMLFormElement | null>(null)

  const liveSearchInput = useMemo(
    () => ({
      freeText: searchQuery.trim(),
      playerName: playerFilter.trim(),
      cardNumber: cardNumberFilter.trim(),
    }),
    [searchQuery, playerFilter, cardNumberFilter],
  )

  const composedQuery = useMemo(
    () => buildCatalogSearchQuery(liveSearchInput, setContext),
    [liveSearchInput, setContext],
  )

  const rankedResults = useMemo(
    () =>
      rankCatalogResults(
        mergeCatalogSearchResults(searchResults, localResults),
        setContext,
        {
          playerName: liveSearchInput.playerName,
          cardNumber: liveSearchInput.cardNumber,
        },
      ),
    [searchResults, localResults, setContext, liveSearchInput],
  )

  const partitioned = useMemo(
    () => partitionRankedResults(rankedResults),
    [rankedResults],
  )

  useEffect(() => {
    void getCollectionTree()
      .then((data) => setTree(data.collections))
      .catch(() => setTree([]))
  }, [])

  useEffect(() => {
    if (!presetCollectionId) {
      setSetContext(null)
      return
    }

    let cancelled = false
    void getCollection(presetCollectionId)
      .then((collection) => {
        if (cancelled) return
        const fromCollection = setContextFromCollection(collection)
        if (fromCollection) {
          setSetContext(fromCollection)
          return
        }
        setSetContext(initialSetContext)
      })
      .catch(() => {
        if (!cancelled) setSetContext(initialSetContext)
      })

    return () => {
      cancelled = true
    }
  }, [presetCollectionId, initialSetContext])

  useEffect(() => {
    const cardSetId = setContext?.cardSetId
    if (!cardSetId) {
      setParallelDefinitions([])
      return
    }
    let cancelled = false
    void listParallelDefinitions(cardSetId)
      .then((data) => {
        if (cancelled) return
        setParallelDefinitions(data.items)
        if (presetParallel) {
          const match = data.items.find(
            (item) => item.name.toLowerCase() === presetParallel.toLowerCase(),
          )
          if (match) {
            setParallelSelect(match.name)
            setForm((current) => ({
              ...current,
              parallel: match.name,
              serial_total:
                match.serial_limit != null
                  ? String(match.serial_limit)
                  : current.serial_total,
            }))
          } else {
            setParallelSelect(PARALLEL_UNKNOWN_VALUE)
            setUnknownParallel(presetParallel)
          }
        }
      })
      .catch(() => {
        if (!cancelled) setParallelDefinitions([])
      })
    return () => {
      cancelled = true
    }
  }, [setContext?.cardSetId, presetParallel])

  const selectedParallelDefinition = useMemo(() => {
    if (
      parallelSelect === PARALLEL_STANDARD_VALUE ||
      parallelSelect === PARALLEL_UNKNOWN_VALUE
    ) {
      return null
    }
    return (
      parallelDefinitions.find((item) => item.name === parallelSelect) ?? null
    )
  }, [parallelDefinitions, parallelSelect])

  const useParallelDropdown = parallelDefinitions.length > 0

  function applyParallelSelection(nextSelect: string, unknownName = '') {
    setParallelSelect(nextSelect)
    if (nextSelect === PARALLEL_STANDARD_VALUE) {
      setForm((current) => ({ ...current, parallel: '', serial_total: '' }))
      setDirtyFields((current) => {
        const next = new Set(current)
        next.add('parallel')
        return next
      })
      return
    }
    if (nextSelect === PARALLEL_UNKNOWN_VALUE) {
      setUnknownParallel(unknownName)
      setForm((current) => ({ ...current, parallel: unknownName }))
      setDirtyFields((current) => {
        const next = new Set(current)
        next.add('parallel')
        return next
      })
      return
    }
    const def = parallelDefinitions.find((item) => item.name === nextSelect)
    setForm((current) => ({
      ...current,
      parallel: nextSelect,
      serial_total:
        def?.serial_limit != null
          ? String(def.serial_limit)
          : def?.one_of_one
            ? '1'
            : '',
      serial_number:
        def?.one_of_one && !current.serial_number ? '1' : current.serial_number,
    }))
    setDirtyFields((current) => {
      const next = new Set(current)
      next.add('parallel')
      return next
    })
  }

  useEffect(() => {
    setForm((current) => {
      // Keep catalog-applied identification fields intact when query params change.
      if (catalogFilled) {
        return {
          ...current,
          collection_id: presetCollectionId || current.collection_id,
        }
      }
      return {
        ...current,
        collection_id: presetCollectionId || current.collection_id,
        year: presetYear || current.year,
        manufacturer: presetManufacturer || current.manufacturer,
        set_name: presetSetName || current.set_name,
        sport: presetSport ?? current.sport,
      }
    })
  }, [
    presetCollectionId,
    presetYear,
    presetManufacturer,
    presetSetName,
    presetSport,
    catalogFilled,
  ])

  useEffect(() => {
    if (!setContext) return
    setForm((current) => ({
      ...current,
      ...prefillFromLinkedSet(current, setContext, dirtyFields),
    }))
    // Only re-run when linked set context arrives/changes — not on every dirty edit.
    // eslint-disable-next-line react-hooks/exhaustive-deps -- intentional
  }, [setContext])

  // Manual entry: suggest a strong local checklist match (never player-only).
  useEffect(() => {
    if (mode !== 'manual' || !setContext?.collectionId || form.checklist_entry_id) {
      setPossibleMatch(null)
      return
    }
    const number = form.card_number.trim()
    if (!number) {
      setPossibleMatch(null)
      return
    }
    let cancelled = false
    const handle = window.setTimeout(() => {
      void suggestChecklistMatch(setContext.collectionId, {
        card_number: number,
        subset: form.subset.trim() || undefined,
        player_name: form.player_name.trim() || undefined,
      })
        .then((result) => {
          if (cancelled) return
          if (
            result.status === 'suggested' &&
            result.match &&
            (result.confidence === 'high' || result.confidence === 'medium')
          ) {
            setPossibleMatch(result.match)
          } else {
            setPossibleMatch(null)
          }
        })
        .catch(() => {
          if (!cancelled) setPossibleMatch(null)
        })
    }, 350)
    return () => {
      cancelled = true
      window.clearTimeout(handle)
    }
  }, [
    mode,
    setContext?.collectionId,
    form.card_number,
    form.subset,
    form.player_name,
    form.checklist_entry_id,
  ])

  // Checklist-backed collections: live-search the local checklist (never CardSight).
  // Otherwise search the local catalog as the user types.
  useEffect(() => {
    if (mode !== 'search') return
    const localQuery = buildCatalogSearchQuery(
      {
        freeText: debouncedFreeText,
        playerName: debouncedPlayer,
        cardNumber: debouncedCardNumber,
      },
      setContext,
    )
    if (!localQuery && !debouncedPlayer && !debouncedCardNumber) {
      setLocalResults([])
      setLocalLoading(false)
      return
    }

    let cancelled = false
    setLocalLoading(true)

    const run = async () => {
      try {
        if (setContext?.cardSetId && (debouncedPlayer.length >= 2 || debouncedCardNumber)) {
          const releaseResponse = await searchCardSetCards(setContext.cardSetId, {
            player: debouncedPlayer || debouncedFreeText || undefined,
            cardNumber: debouncedCardNumber || undefined,
            limit: 40,
          })
          if (!cancelled) {
            setLocalResults(
              releaseResponse.results.map((card) => ({
                ...card,
                match_source: card.match_source ?? 'release',
              })),
            )
          }
          return
        }
        if (!localQuery) {
          if (!cancelled) setLocalResults([])
          return
        }
        const data = await searchCatalog(localQuery, 20, 'local')
        if (!cancelled) setLocalResults(data.results)
      } catch {
        if (!cancelled) setLocalResults([])
      } finally {
        if (!cancelled) setLocalLoading(false)
      }
    }
    void run()

    return () => {
      cancelled = true
    }
  }, [
    mode,
    debouncedFreeText,
    debouncedPlayer,
    debouncedCardNumber,
    setContext,
  ])

  async function runExternalCatalogSearch(options: { allDatabases?: boolean } = {}) {
    const searchInput = liveSearchInput
    const releasePlayer =
      searchInput.playerName ||
      (setContext?.cardSetId ? searchInput.freeText : '')
    const releaseInput = {
      freeText: '',
      playerName: releasePlayer,
      cardNumber: searchInput.cardNumber,
    }
    const broadQuery = buildCatalogSearchQuery(searchInput, setContext)
    const canReleaseSearch =
      Boolean(setContext?.cardSetId) && releaseSearchEligible(releaseInput)

    if (!broadQuery && !canReleaseSearch) {
      setSearchError('Enter at least 2 characters (or a card number) to search.')
      return
    }

    const cacheKey = catalogSubmitCacheKey({
      playerName: releasePlayer || searchInput.playerName,
      cardNumber: searchInput.cardNumber,
      freeText: searchInput.freeText,
      releaseId: setContext?.providerReleaseId,
    })

    const cached = submittedExternalCacheRef.current.get(cacheKey)
    if (cached) {
      setSearchResults(cached)
      setLastSubmittedKey(cacheKey)
      setSearchError(null)
      setSearchWarning('Showing cached results for this query.')
      setSearchLoading(false)
      return
    }

    const requestId = ++searchRequestSerialRef.current
    setSearchLoading(true)
    setSearchError(null)
    setSearchWarning(null)
    setLastSubmittedKey(cacheKey)

    try {
      let releaseCards: CatalogCard[] = []
      let broadCards: CatalogCard[] = []
      let warning: string | null = null
      let externalMade = false

      // Set-backed: one release-scoped call. "Search all" also runs broad catalog.
      if (canReleaseSearch && setContext?.cardSetId) {
        const releaseResponse = await searchCardSetCards(setContext.cardSetId, {
          player: releasePlayer || undefined,
          cardNumber: searchInput.cardNumber || undefined,
          limit: 20,
        })
        if (requestId !== searchRequestSerialRef.current) return
        releaseCards = releaseResponse.results.map((card) => ({
          ...card,
          match_source: card.match_source ?? 'release',
        }))
        if (releaseResponse.external_call_made) externalMade = true
      }

      const wantBroad =
        options.allDatabases ||
        !canReleaseSearch ||
        releaseCards.length === 0

      if (wantBroad && broadQuery) {
        // One external catalog request (provider=auto). Local already shown live.
        const data = await searchCatalog(broadQuery, 20, 'auto')
        if (requestId !== searchRequestSerialRef.current) return
        broadCards = data.results.filter((card) => card.provider !== 'local')
        if (data.warning || data.fallback_used) {
          warning = data.warning
            ? `External catalog notice (${data.warning}). Showing available fallback results.`
            : 'Showing fallback catalog results.'
        }
      }

      if (requestId !== searchRequestSerialRef.current) return
      const merged = mergeCatalogSearchResults(releaseCards, broadCards)
      submittedExternalCacheRef.current.set(cacheKey, merged)
      setSearchResults(merged)
      setSearchWarning(
        warning ||
          (externalMade
            ? null
            : merged.length
              ? 'Results loaded from cache or local sources.'
              : null),
      )
    } catch (err) {
      if (requestId !== searchRequestSerialRef.current) return
      setSearchResults([])
      setSearchError(
        err instanceof ApiError
          ? err.message
          : 'Catalog provider unavailable. You can enter the card manually.',
      )
    } finally {
      if (requestId === searchRequestSerialRef.current) {
        setSearchLoading(false)
      }
    }
  }

  function updateField<K extends keyof FormState>(key: K, value: FormState[K]) {
    if (
      key === 'sport' ||
      key === 'player_name' ||
      key === 'year' ||
      key === 'manufacturer' ||
      key === 'set_name' ||
      key === 'subset' ||
      key === 'card_number' ||
      key === 'team' ||
      key === 'parallel' ||
      key === 'image_url' ||
      key === 'collection_id' ||
      key === 'rookie_card' ||
      key === 'autograph' ||
      key === 'memorabilia'
    ) {
      setDirtyFields((current) => new Set(current).add(key as AutofillField))
    }
    setForm((current) => {
      const next = { ...current, [key]: value }
      if (key === 'estimated_value' && current.valuation_is_manual === false) {
        next.valuation_is_manual = true
      }
      return next
    })
  }

  function applyCatalogCard(card: CatalogCard) {
    setSelectedCatalog(card)
    setCatalogFilled(true)
    setValuation(null)
    setValuationError(null)
    setForm((current) => {
      const filled = applyCatalogAutofill(current, card, setContext, dirtyFields)
      return {
        ...current,
        ...filled,
        // Preserve an already-uploaded local image over provider art.
        local_image_path: current.local_image_path,
        local_image_thumb_path: current.local_image_thumb_path,
        local_image_preview: current.local_image_preview,
        image_url: current.local_image_path ? current.image_url : filled.image_url,
        estimated_value: '',
        valuation_source: '',
        valuation_updated_at: '',
        valuation_confidence: '',
        valuation_is_manual: false,
      }
    })

    window.requestAnimationFrame(() => {
      ownershipFormRef.current?.scrollIntoView({
        behavior: 'smooth',
        block: 'start',
      })
    })
  }

  async function handleLocalImageUpload(file: File | null) {
    if (!file) return
    setImageUploading(true)
    setImageUploadError(null)
    try {
      const uploaded = await uploadCardImage(file)
      setDirtyFields((current) => new Set(current).add('image_url'))
      setForm((current) => ({
        ...current,
        local_image_path: uploaded.local_image_path,
        local_image_thumb_path: uploaded.local_image_thumb_path,
        local_image_preview: uploaded.thumb_url || uploaded.url,
      }))
    } catch (err) {
      setImageUploadError(
        err instanceof ApiError ? err.message : 'Unable to upload image.',
      )
    } finally {
      setImageUploading(false)
    }
  }

  function clearLocalImage() {
    setDirtyFields((current) => new Set(current).add('image_url'))
    setForm((current) => ({
      ...current,
      local_image_path: '',
      local_image_thumb_path: '',
      local_image_preview: '',
    }))
  }

  function clearCatalogMatch() {
    setSelectedCatalog(null)
    setCatalogFilled(false)
    setValuation(null)
    setValuationError(null)
    setForm((current) => ({
      ...current,
      catalog_provider: '',
      catalog_card_id: '',
      checklist_entry_id: '',
      valuation_source: '',
      valuation_updated_at: '',
      valuation_confidence: '',
      valuation_is_manual: false,
    }))
  }

  async function handleGetValuation() {
    if (!form.catalog_provider || !form.catalog_card_id) {
      setValuationError('Select a catalog card before requesting a valuation.')
      return
    }
    setValuationLoading(true)
    setValuationError(null)
    try {
      const result = await getCatalogValuation(
        form.catalog_provider,
        form.catalog_card_id,
        {
          condition: emptyToNull(form.condition) ?? undefined,
          grading_company: emptyToNull(form.grading_company) ?? undefined,
          grade: emptyToNull(form.grade) ?? undefined,
        },
      )
      setValuation(result)
    } catch (err) {
      setValuation(null)
      setValuationError(
        err instanceof ApiError
          ? err.message
          : 'Valuation unavailable. Enter an estimated value manually.',
      )
    } finally {
      setValuationLoading(false)
    }
  }

  function applyEstimate() {
    if (!valuation || valuation.estimated_value == null) return
    setForm((current) => ({
      ...current,
      estimated_value: valuation.estimated_value ?? '',
      valuation_source: valuation.source,
      valuation_updated_at: valuation.retrieved_at,
      valuation_confidence: valuation.confidence,
      valuation_is_manual: false,
    }))
  }

  function validate(): string | null {
    if (!form.player_name.trim()) return 'Player name is required.'
    if (!form.year.trim()) return 'Year is required.'
    const year = parseYearForSubmit(form.year)
    if (year == null) {
      return 'Year must be a whole number or season like 2025-26.'
    }
    if (!form.manufacturer.trim()) return 'Manufacturer is required.'
    if (!form.set_name.trim()) return 'Set name is required.'
    if (!form.card_number.trim()) return 'Card number is required.'

    const quantity = Number(form.quantity)
    if (!Number.isInteger(quantity) || quantity < 1) {
      return 'Quantity must be an integer greater than zero.'
    }

    for (const [label, value] of [
      ['Purchase price', form.purchase_price],
      ['Estimated value', form.estimated_value],
    ] as const) {
      if (value.trim() !== '') {
        const amount = Number(value)
        if (Number.isNaN(amount) || amount < 0) {
          return `${label} must be a valid number that is not negative.`
        }
      }
    }

    for (const [label, value] of [
      ['Serial number', form.serial_number],
      ['Serial total', form.serial_total],
    ] as const) {
      if (value.trim() !== '') {
        const amount = Number(value)
        if (!Number.isInteger(amount) || amount < 1) {
          return `${label} must be an integer of 1 or greater.`
        }
      }
    }

    if (form.image_url.trim() && !form.local_image_path) {
      try {
        new URL(form.image_url.trim())
      } catch {
        return 'Image URL must be a valid URL.'
      }
    }

    return null
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setClientError(null)
    setApiError(null)
    setSuccess(null)

    const validationError = validate()
    if (validationError) {
      setClientError(validationError)
      return
    }

    const payload: CardCreate = {
      sport: form.sport,
      player_name: form.player_name.trim(),
      year: parseYearForSubmit(form.year) as number,
      manufacturer: form.manufacturer.trim(),
      set_name: form.set_name.trim(),
      card_number: form.card_number.trim(),
      team: emptyToNull(form.team),
      parallel: emptyToNull(form.parallel),
      subset: emptyToNull(form.subset),
      quantity: Number(form.quantity),
      rookie_card: form.rookie_card,
      autograph: form.autograph,
      memorabilia: form.memorabilia,
      serial_number: parseOptionalNumber(form.serial_number),
      serial_total: parseOptionalNumber(form.serial_total),
      condition: emptyToNull(form.condition),
      grading_company: emptyToNull(form.grading_company),
      grade: emptyToNull(form.grade),
      purchase_price: emptyToNull(form.purchase_price),
      purchase_date: emptyToNull(form.purchase_date),
      estimated_value: emptyToNull(form.estimated_value),
      storage_location: emptyToNull(form.storage_location),
      notes: emptyToNull(form.notes),
      favorite: form.favorite,
      for_trade: form.for_trade,
      for_sale: form.for_sale,
      wishlist: form.wishlist,
      image_url: emptyToNull(form.image_url),
      local_image_path: emptyToNull(form.local_image_path),
      local_image_thumb_path: emptyToNull(form.local_image_thumb_path),
      collection_id: form.collection_id || null,
      catalog_provider: emptyToNull(form.catalog_provider),
      catalog_card_id: emptyToNull(form.catalog_card_id),
      checklist_entry_id: emptyToNull(form.checklist_entry_id),
      valuation_source: emptyToNull(form.valuation_source),
      valuation_updated_at: emptyToNull(form.valuation_updated_at),
      valuation_confidence: emptyToNull(form.valuation_confidence),
      valuation_is_manual: form.valuation_is_manual,
    }

    setSubmitting(true)
    try {
      await createCard(payload)
      recordSessionCardAdded()
      setSuccess('Card created successfully. Redirecting…')
      window.setTimeout(() => {
        if (form.collection_id) {
          navigate(`/collections/${form.collection_id}`)
        } else {
          navigate('/cards')
        }
      }, 900)
    } catch (err) {
      setApiError(
        err instanceof ApiError ? err.message : 'Unable to create card. Please try again.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  const catalogClass = catalogFilled ? ' field--catalog' : ''
  const setBacked = isSetBackedAddContext(setContext)
  const hasUserSearchInput = Boolean(composedQuery)

  if (
    fromChecklist &&
    form.checklist_entry_id &&
    form.collection_id &&
    setContext?.cardSetId
  ) {
    return (
      <div className="page">
        <PageHeader
          title="Add Copy"
          description="Choose a parallel, then add this card to your collection."
          actions={
            <Link
              to={`/collections/${form.collection_id}`}
              className="button button--ghost"
            >
              Back
            </Link>
          }
        />
        <AddCopyDialog
          open
          embedded
          collectionId={form.collection_id}
          cardSetId={setContext.cardSetId}
          identity={{
            checklistEntryId: form.checklist_entry_id,
            playerName: form.player_name || 'Unknown',
            cardNumber: form.card_number || '—',
            subset: form.subset || null,
            team: form.team || null,
          }}
          onClose={() => navigate(`/collections/${form.collection_id}`)}
          onImportSet={() =>
            navigate(`/collections/${form.collection_id}`)
          }
          onAdded={() => navigate(`/collections/${form.collection_id}`)}
        />
      </div>
    )
  }

  function renderRankedCard(item: RankedCatalogCard) {
    const { card } = item
    const year = displayYear(card.year)
    const manufacturer = displayManufacturer(card.manufacturer)
    const setName = displaySetName(card.set_name)
    const number = displayCardNumber(card.card_number)
    const team = displayOptional(card.team)
    const parallel = displayOptional(card.parallel)
    const subset = displayOptional(card.subset_name || card.subset)
    const group = displayOptional(card.checklist_group)
    const hasImage = catalogResultHasImage(card.image_url)
    const selected =
      (card.checklist_entry_id &&
        selectedCatalog?.checklist_entry_id === card.checklist_entry_id) ||
      (selectedCatalog?.provider === card.provider &&
        selectedCatalog?.provider_card_id === card.provider_card_id)

    return (
      <li
        key={
          card.checklist_entry_id
            ? `checklist:${card.checklist_entry_id}`
            : `${card.provider}:${card.provider_card_id}`
        }
      >
        <article
          className={`catalog-result${selected ? ' catalog-result--selected' : ''}`}
        >
          {hasImage ? (
            <img src={card.image_url!} alt="" className="catalog-result__image" />
          ) : (
            <div className="catalog-result__image catalog-result__image--missing">
              No image
            </div>
          )}
          <div className="catalog-result__body">
            <div className="catalog-result__header">
              <p className="catalog-result__title">
                {number ? `#${number}` : 'Card # unavailable'}
                {subset ? (
                  <span className="catalog-result__subset"> · {subset}</span>
                ) : null}
              </p>
              {setBacked ? (
                <span
                  className={`chip${
                    item.matchesCurrentSet ? ' chip--match' : ' chip--other'
                  }`}
                >
                  {item.matchesCurrentSet
                    ? card.match_source === 'release'
                      ? FROM_THIS_SET_LABEL
                      : 'Matches current set'
                    : 'Other set'}
                </span>
              ) : null}
            </div>
            <p className="catalog-result__meta">
              {[card.player_name, team].filter(Boolean).join(' · ') ||
                'Player unavailable'}
            </p>
            <p className="catalog-result__meta muted">
              {[year, manufacturer, setName, group ? `group ${group}` : null]
                .filter(Boolean)
                .join(' · ') || 'Set details unavailable'}
            </p>
            <dl className="catalog-result__facts">
              {number ? (
                <div>
                  <dt>Card #</dt>
                  <dd>{number}</dd>
                </div>
              ) : (
                <div>
                  <dt>Card #</dt>
                  <dd className="muted">{CARD_NUMBER_UNAVAILABLE_MSG}</dd>
                </div>
              )}
              {subset ? (
                <div>
                  <dt>Subset</dt>
                  <dd>{subset}</dd>
                </div>
              ) : null}
              {team ? (
                <div>
                  <dt>Team</dt>
                  <dd>{team}</dd>
                </div>
              ) : null}
              {parallel ? (
                <div>
                  <dt>Parallel</dt>
                  <dd>{parallel}</dd>
                </div>
              ) : null}
              {group ? (
                <div>
                  <dt>Group</dt>
                  <dd>{group}</dd>
                </div>
              ) : null}
            </dl>
            <div className="catalog-result__tags">
              <SportBadge sport={card.sport} />
              {card.rookie_card ? (
                <span className="chip chip--rookie">Rookie</span>
              ) : null}
            </div>
            <div className="catalog-result__actions">
              <button
                type="button"
                className="button button--primary button--small"
                onClick={() => applyCatalogCard(card)}
                disabled={searchLoading || submitting}
              >
                {item.primaryActionLabel}
              </button>
            </div>
          </div>
        </article>
      </li>
    )
  }

  return (
    <div className="page">
      <PageHeader
        title="Add Card"
        description="Search for a card, then add it to a collection."
      />

      {setBacked ? (
        <aside className="set-context-banner" aria-label="Current set context">
          <p className="set-context-banner__eyebrow">Adding to</p>
          <p className="set-context-banner__title">{setContext.collectionName}</p>
          <p className="set-context-banner__meta">
            {[
              setContext.setDisplayName,
              setContext.year,
              setContext.manufacturer || setContext.brand,
            ]
              .filter(Boolean)
              .join(' · ')}
          </p>
        </aside>
      ) : null}

      <div className="mode-toggle" role="tablist" aria-label="Add card mode">
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'search'}
          className={`mode-toggle__button${mode === 'search' ? ' mode-toggle__button--active' : ''}`}
          onClick={() => setMode('search')}
        >
          Search
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'manual'}
          className={`mode-toggle__button${mode === 'manual' ? ' mode-toggle__button--active' : ''}`}
          onClick={() => setMode('manual')}
        >
          Enter manually
        </button>
      </div>

      {mode === 'search' ? (
        <section className="catalog-search panel">
          <label className="field">
            <span>Find a card</span>
            <div className="catalog-search__input-row">
              <input
                type="search"
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') {
                    event.preventDefault()
                    void runExternalCatalogSearch()
                  }
                }}
                placeholder={
                  setBacked
                    ? 'Player name or card number…'
                    : '1996 Topps Allen Iverson 171'
                }
                autoFocus
              />
              <button
                type="button"
                className="button button--primary"
                disabled={searchLoading || submitting}
                onClick={() => void runExternalCatalogSearch()}
                aria-label="Search"
              >
                Search
              </button>
            </div>
          </label>

          <div className="catalog-search__advanced-toggle">
            <button
              type="button"
              className="button button--ghost button--small"
              onClick={() => setShowAdvancedSearch((open) => !open)}
            >
              {showAdvancedSearch
                ? 'Hide player / number fields'
                : 'Search by player or card number'}
            </button>
          </div>

          {showAdvancedSearch ? (
            <div className="form-grid catalog-search__filters">
              <label className="field">
                <span>
                  Player name <em className="optional">optional</em>
                </span>
                <input
                  type="text"
                  value={playerFilter}
                  onChange={(event) => setPlayerFilter(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') {
                      event.preventDefault()
                      void runExternalCatalogSearch()
                    }
                  }}
                  placeholder="Mitchell Robinson"
                />
              </label>
              <label className="field">
                <span>
                  Card number <em className="optional">optional</em>
                </span>
                <input
                  type="text"
                  value={cardNumberFilter}
                  onChange={(event) => setCardNumberFilter(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') {
                      event.preventDefault()
                      void runExternalCatalogSearch()
                    }
                  }}
                  placeholder="148"
                />
              </label>
            </div>
          ) : null}

          <div className="catalog-search__actions">
            <button
              type="button"
              className="button button--ghost button--small"
              disabled={searchLoading || submitting}
              onClick={() => void runExternalCatalogSearch({ allDatabases: true })}
            >
              Search beyond this set
            </button>
          </div>

          <p className="muted catalog-search__hint">
            {setBacked
              ? `Results update as you type. Press Enter or Search for ${setContextLabel(setContext)}.`
              : 'Results update as you type. Press Enter or Search to look further.'}
          </p>

          {localLoading && !searchLoading ? (
            <p className="muted">Searching local catalog…</p>
          ) : null}
          {searchLoading ? <p className="muted">Searching…</p> : null}
          {searchError ? (
            <StatusMessage tone="error" message={searchError} />
          ) : null}
          {searchWarning && !searchError ? (
            <StatusMessage tone="info" message={searchWarning} />
          ) : null}

          {!searchLoading &&
          !searchError &&
          hasUserSearchInput &&
          rankedResults.length === 0 ? (
            <div className="catalog-empty">
              <p>
                {setBacked
                  ? `No exact match in ${setContextLabel(setContext)}`
                  : 'No matching catalog record is currently available in CardVault.'}
              </p>
              <div className="catalog-empty__actions">
                <button
                  type="button"
                  className="button button--secondary"
                  onClick={() => setMode('manual')}
                >
                  Enter Manually
                </button>
                <Link to="/catalog/import" className="button button--ghost">
                  Import Checklist
                </Link>
              </div>
            </div>
          ) : null}

          {rankedResults.length > 0 ? (
            <div className="catalog-results-groups">
              {setBacked && partitioned.currentSet.length === 0 ? (
                <p className="catalog-results-note">
                  No exact match in {setContextLabel(setContext)}
                </p>
              ) : null}

              {partitioned.currentSet.length > 0 ? (
                <div className="catalog-results-group">
                  <h3 className="catalog-results-group__title">
                    {partitioned.currentSet.some(
                      (item) => item.card.match_source === 'release',
                    )
                      ? FROM_THIS_SET_LABEL
                      : 'Matches current set'}
                  </h3>
                  <ul className="catalog-results">
                    {partitioned.currentSet.map(renderRankedCard)}
                  </ul>
                </div>
              ) : null}

              {partitioned.other.length > 0 ? (
                <div className="catalog-results-group">
                  <h3 className="catalog-results-group__title">
                    {setBacked ? 'Other set' : 'Results'}
                  </h3>
                  <ul className="catalog-results">
                    {partitioned.other.map(renderRankedCard)}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}

          {selectedCatalog || form.checklist_entry_id ? (
            <div className="selected-catalog" aria-label="Matched checklist card">
              <div>
                <p className="selected-catalog__label">Matched checklist card</p>
                <p className="selected-catalog__title">
                  #{form.card_number || selectedCatalog?.card_number || '—'}
                  {form.subset || selectedCatalog?.subset
                    ? ` · ${form.subset || selectedCatalog?.subset}`
                    : ''}
                </p>
                <p className="muted">
                  {[form.player_name || selectedCatalog?.player_name, form.team || selectedCatalog?.team]
                    .filter(Boolean)
                    .join(' · ') || 'Review identity below before saving.'}
                </p>
              </div>
              <div className="selected-catalog__actions">
                <button
                  type="button"
                  className="button button--primary button--small"
                  onClick={() =>
                    ownershipFormRef.current?.scrollIntoView({
                      behavior: 'smooth',
                      block: 'start',
                    })
                  }
                >
                  Continue
                </button>
                <button
                  type="button"
                  className="button button--ghost button--small"
                  onClick={clearCatalogMatch}
                >
                  Change match
                </button>
              </div>
            </div>
          ) : null}
        </section>
      ) : (
        <p className="muted">
          Manual mode skips catalog search. Fill identification fields yourself — provider data is
          optional.
        </p>
      )}

      {clientError ? <StatusMessage tone="error" message={clientError} /> : null}
      {apiError ? <StatusMessage tone="error" message={apiError} /> : null}
      {success ? <StatusMessage tone="success" message={success} /> : null}

      <form
        ref={ownershipFormRef}
        className="card-form"
        onSubmit={(event) => void handleSubmit(event)}
        noValidate
      >
        <Section title="Card Identification" defaultOpen={!catalogFilled || mode === 'manual'}>
          {possibleMatch && !form.checklist_entry_id ? (
            <aside className="possible-match" aria-label="Possible checklist match">
              <p className="possible-match__label">Possible checklist match</p>
              <p className="possible-match__title">
                #{possibleMatch.card_number}
                {possibleMatch.subset ? ` · ${possibleMatch.subset}` : ''}
              </p>
              <p className="muted">{possibleMatch.player_name}</p>
              <button
                type="button"
                className="button button--secondary button--small"
                onClick={() => {
                  setForm((current) => ({
                    ...current,
                    card_number: possibleMatch.card_number,
                    player_name: possibleMatch.player_name,
                    team: possibleMatch.team || current.team,
                    subset: possibleMatch.subset || current.subset,
                    checklist_entry_id: possibleMatch.checklist_entry_id,
                    catalog_provider: current.catalog_provider || 'local',
                    catalog_card_id: possibleMatch.checklist_entry_id,
                  }))
                  setCatalogFilled(true)
                  setPossibleMatch(null)
                }}
              >
                Use this match
              </button>
            </aside>
          ) : null}
          <div className="form-grid">
            <label className={`field${catalogClass}`}>
              <span>
                Sport <em className="required">required</em>
              </span>
              <select
                value={form.sport}
                onChange={(event) => updateField('sport', event.target.value as Sport)}
                required
              >
                <option value="baseball">Baseball</option>
                <option value="basketball">Basketball</option>
              </select>
            </label>
            <label className={`field${catalogClass}`}>
              <span>
                Player name <em className="required">required</em>
              </span>
              <input
                type="text"
                value={form.player_name}
                onChange={(event) => updateField('player_name', event.target.value)}
                required
              />
            </label>
            <label className={`field${catalogClass}`}>
              <span>
                Year <em className="required">required</em>
              </span>
              <input
                type="text"
                inputMode="numeric"
                placeholder="2025-26"
                value={form.year}
                onChange={(event) => updateField('year', event.target.value)}
                required
              />
            </label>
            <label className={`field${catalogClass}`}>
              <span>
                Manufacturer <em className="required">required</em>
              </span>
              <input
                type="text"
                value={form.manufacturer}
                onChange={(event) => updateField('manufacturer', event.target.value)}
                required
              />
            </label>
            <label className={`field${catalogClass}`}>
              <span>
                Set name <em className="required">required</em>
              </span>
              <input
                type="text"
                value={form.set_name}
                onChange={(event) => updateField('set_name', event.target.value)}
                required
              />
            </label>
            <label className={`field${catalogClass}`}>
              <span>
                Card number <em className="required">required</em>
              </span>
              <input
                type="text"
                value={form.card_number}
                onChange={(event) => updateField('card_number', event.target.value)}
                required
              />
              {selectedCatalog &&
              (selectedCatalog.card_number_available === false ||
                !displayCardNumber(selectedCatalog.card_number)) &&
              !form.card_number.trim() ? (
                <span className="field__hint muted">{CARD_NUMBER_UNAVAILABLE_MSG}</span>
              ) : null}
            </label>
            <label className={`field${catalogClass}`}>
              <span>
                Team <em className="optional">optional</em>
              </span>
              <input
                type="text"
                value={form.team}
                onChange={(event) => updateField('team', event.target.value)}
              />
            </label>
            <label className={`field${catalogClass}`}>
              <span>
                Parallel <em className="optional">optional</em>
              </span>
              {useParallelDropdown ? (
                <>
                  <select
                    value={
                      parallelSelect === PARALLEL_UNKNOWN_VALUE
                        ? PARALLEL_UNKNOWN_VALUE
                        : parallelSelect
                    }
                    onChange={(event) =>
                      applyParallelSelection(event.target.value)
                    }
                  >
                    <option value={PARALLEL_STANDARD_VALUE}>Standard</option>
                    {parallelDefinitions.map((item) => (
                      <option key={item.id ?? item.name} value={item.name}>
                        {item.one_of_one || item.serial_limit === 1
                          ? `${item.name} (1/1)`
                          : item.serial_limit != null
                            ? `${item.name} /${item.serial_limit}`
                            : item.name}
                      </option>
                    ))}
                    <option value={PARALLEL_UNKNOWN_VALUE}>
                      Unknown parallel…
                    </option>
                  </select>
                  {parallelSelect === PARALLEL_UNKNOWN_VALUE ? (
                    <input
                      type="text"
                      value={unknownParallel}
                      placeholder="Enter parallel name"
                      onChange={(event) => {
                        const value = event.target.value
                        setUnknownParallel(value)
                        updateField('parallel', value)
                      }}
                      style={{ marginTop: '0.45rem' }}
                    />
                  ) : null}
                </>
              ) : (
                <input
                  type="text"
                  value={form.parallel}
                  onChange={(event) => updateField('parallel', event.target.value)}
                />
              )}
            </label>
            <label className={`field${catalogClass}`}>
              <span>
                Subset / insert <em className="optional">optional</em>
              </span>
              <input
                type="text"
                value={form.subset}
                onChange={(event) => updateField('subset', event.target.value)}
              />
            </label>
          </div>
        </Section>

        <Section title="Card image" defaultOpen>
          <div className="image-upload">
            {form.local_image_preview || form.image_url ? (
              <div className="image-upload__preview">
                <img
                  src={
                    mediaUrl(form.local_image_preview) ||
                    form.image_url ||
                    undefined
                  }
                  alt=""
                />
                <p className="muted">
                  {form.local_image_path
                    ? 'Local upload'
                    : form.image_url
                      ? 'Provider image'
                      : null}
                </p>
              </div>
            ) : (
              <p className="muted image-upload__empty">No image</p>
            )}
            <label className="field">
              <span>
                Upload front image <em className="optional">optional</em>
              </span>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                disabled={imageUploading || submitting}
                onChange={(event) => {
                  const file = event.target.files?.[0] ?? null
                  void handleLocalImageUpload(file)
                  event.currentTarget.value = ''
                }}
              />
            </label>
            <p className="muted">
              JPEG, PNG, or WebP up to 10 MB. Stored locally; not required.
            </p>
            {imageUploading ? <p className="muted">Uploading…</p> : null}
            {imageUploadError ? (
              <StatusMessage tone="error" message={imageUploadError} />
            ) : null}
            {form.local_image_path ? (
              <button
                type="button"
                className="button button--ghost button--small"
                onClick={clearLocalImage}
              >
                Remove local image
              </button>
            ) : null}
            <label className={`field${catalogClass}`}>
              <span>
                Provider image URL <em className="optional">optional</em>
              </span>
              <input
                type="url"
                value={form.image_url}
                onChange={(event) => updateField('image_url', event.target.value)}
                placeholder="https://"
              />
            </label>
          </div>
        </Section>

        <Section title="Features and Grading" defaultOpen>
          <div className="form-grid">
            <label className={`field field--checkbox${catalogClass}`}>
              <input
                type="checkbox"
                checked={form.rookie_card}
                onChange={(event) => updateField('rookie_card', event.target.checked)}
              />
              <span>Rookie card</span>
            </label>
            <label className={`field field--checkbox${catalogClass}`}>
              <input
                type="checkbox"
                checked={form.autograph}
                onChange={(event) => updateField('autograph', event.target.checked)}
              />
              <span>Autograph</span>
            </label>
            <label className={`field field--checkbox${catalogClass}`}>
              <input
                type="checkbox"
                checked={form.memorabilia}
                onChange={(event) => updateField('memorabilia', event.target.checked)}
              />
              <span>Memorabilia</span>
            </label>
            <label className="field">
              <span>
                Condition <em className="optional">optional</em>
              </span>
              <select
                value={form.condition}
                onChange={(event) => updateField('condition', event.target.value)}
              >
                <option value="">Select condition</option>
                {CARD_CONDITIONS.map((value) => (
                  <option key={value} value={value}>
                    {CARD_CONDITION_LABELS[value]}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>
                Grading company <em className="optional">optional</em>
              </span>
              <input
                type="text"
                value={form.grading_company}
                onChange={(event) => updateField('grading_company', event.target.value)}
                placeholder="PSA"
              />
            </label>
            <label className="field">
              <span>
                Grade <em className="optional">optional</em>
              </span>
              <input
                type="text"
                value={form.grade}
                onChange={(event) => updateField('grade', event.target.value)}
                placeholder="10"
              />
            </label>
            {selectedParallelDefinition?.serial_limit != null ||
            selectedParallelDefinition?.one_of_one ? (
              <label className="field">
                <span>
                  Serial number <em className="optional">optional</em>
                </span>
                <div className="serial-inline">
                  <input
                    type="number"
                    min={1}
                    step={1}
                    value={form.serial_number}
                    onChange={(event) =>
                      updateField('serial_number', event.target.value)
                    }
                    aria-label="Serial number"
                  />
                  <span className="serial-inline__sep">/</span>
                  <span className="serial-inline__total">
                    {selectedParallelDefinition.serial_limit ?? 1}
                  </span>
                </div>
              </label>
            ) : (
              <>
                <label className="field">
                  <span>
                    Serial number <em className="optional">optional</em>
                  </span>
                  <input
                    type="number"
                    min={1}
                    step={1}
                    value={form.serial_number}
                    onChange={(event) =>
                      updateField('serial_number', event.target.value)
                    }
                  />
                </label>
                <label className="field">
                  <span>
                    Serial total <em className="optional">optional</em>
                  </span>
                  <input
                    type="number"
                    min={1}
                    step={1}
                    value={form.serial_total}
                    onChange={(event) =>
                      updateField('serial_total', event.target.value)
                    }
                  />
                </label>
              </>
            )}
          </div>
        </Section>

        <Section title="Ownership and Value" defaultOpen>
          <div className="form-grid">
            <label className="field">
              <span>
                Quantity <em className="required">required</em>
              </span>
              <input
                type="number"
                min={1}
                step={1}
                value={form.quantity}
                onChange={(event) => updateField('quantity', event.target.value)}
                required
              />
            </label>
            <label className="field">
              <span>
                Purchase price <em className="optional">optional</em>
              </span>
              <input
                type="number"
                min={0}
                step="0.01"
                value={form.purchase_price}
                onChange={(event) => updateField('purchase_price', event.target.value)}
              />
            </label>
            <label className="field">
              <span>
                Purchase date <em className="optional">optional</em>
              </span>
              <input
                type="date"
                value={form.purchase_date}
                onChange={(event) => updateField('purchase_date', event.target.value)}
              />
            </label>
            <label className="field field--full">
              <span>
                Estimated value <em className="optional">optional</em>
              </span>
              <input
                type="number"
                min={0}
                step="0.01"
                value={form.estimated_value}
                onChange={(event) => updateField('estimated_value', event.target.value)}
              />
              {form.estimated_value ? (
                <span className="field-note">
                  {form.valuation_is_manual
                    ? 'Marked as a manual estimate.'
                    : form.valuation_source
                      ? `Provider estimate from ${form.valuation_source}.`
                      : 'Estimate on file.'}
                </span>
              ) : null}
            </label>
            <label className="field field--checkbox">
              <input
                type="checkbox"
                checked={form.favorite}
                onChange={(event) => updateField('favorite', event.target.checked)}
              />
              <span>Favorite</span>
            </label>
            <label className="field field--checkbox">
              <input
                type="checkbox"
                checked={form.for_trade}
                onChange={(event) => updateField('for_trade', event.target.checked)}
              />
              <span>For trade</span>
            </label>
            <label className="field field--checkbox">
              <input
                type="checkbox"
                checked={form.for_sale}
                onChange={(event) => updateField('for_sale', event.target.checked)}
              />
              <span>For sale</span>
            </label>
            <label className="field field--checkbox">
              <input
                type="checkbox"
                checked={form.wishlist}
                onChange={(event) => updateField('wishlist', event.target.checked)}
              />
              <span>Wishlist</span>
            </label>
          </div>

          {form.catalog_provider && form.catalog_card_id ? (
            <div className="valuation-box">
              <div className="valuation-box__actions">
                <button
                  type="button"
                  className="button button--secondary"
                  onClick={() => void handleGetValuation()}
                  disabled={valuationLoading}
                >
                  {valuationLoading ? 'Looking up…' : 'Get Estimated Value'}
                </button>
              </div>
              {valuationError ? <StatusMessage tone="error" message={valuationError} /> : null}
              {valuation ? (
                <div className="valuation-box__result">
                  <p className="valuation-box__amount">
                    {formatMoney(valuation.estimated_value)}
                  </p>
                  <p className="muted">
                    {valuation.source} · {formatDate(valuation.retrieved_at)}
                  </p>
                  <p>{valuation.explanation}</p>
                  <button
                    type="button"
                    className="button button--primary button--small"
                    onClick={applyEstimate}
                    disabled={valuation.estimated_value == null}
                  >
                    Apply Estimate
                  </button>
                </div>
              ) : null}
            </div>
          ) : null}
        </Section>

        <Section title="Organization" defaultOpen>
          <div className="form-grid">
            <label className="field">
              <span>
                Collection folder <em className="optional">optional</em>
              </span>
              <select
                value={form.collection_id}
                onChange={(event) => updateField('collection_id', event.target.value)}
              >
                <option value="">Unfiled</option>
                {flattenCollectionTree(tree).map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>
                Storage location <em className="optional">optional</em>
              </span>
              <input
                type="text"
                value={form.storage_location}
                onChange={(event) => updateField('storage_location', event.target.value)}
              />
            </label>
          </div>
        </Section>

        <Section title="Notes" defaultOpen={false}>
          <div className="form-grid">
            <label className="field field--full">
              <span>
                Notes <em className="optional">optional</em>
              </span>
              <textarea
                rows={4}
                value={form.notes}
                onChange={(event) => updateField('notes', event.target.value)}
              />
            </label>
          </div>
        </Section>

        <div className="form-actions">
          <button
            type="button"
            className="button button--ghost"
            onClick={() => navigate('/cards')}
            disabled={submitting}
          >
            Cancel
          </button>
          <button type="submit" className="button button--primary" disabled={submitting}>
            {submitting ? 'Saving…' : 'Create card'}
          </button>
        </div>
      </form>
    </div>
  )
}
