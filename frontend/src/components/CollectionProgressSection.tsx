import { useState } from 'react'
import type { Collection } from '../types/collection'
import type {
  CollectionProgress,
  SubsetProgress,
  VariantGroupProgress,
  VariantProgressRow,
} from '../types/collectionProgress'
import {
  formatProgressPercent,
  formatProgressRatio,
  progressBarValue,
} from '../utils/collectionProgress'

const COLLAPSED_SUBSET_LIMIT = 8
const COLLAPSED_VARIANT_LIMIT = 3

interface CollectionProgressSectionProps {
  collection: Collection
  progress: CollectionProgress | null
  loading?: boolean
  error?: string | null
  onUploadChecklist?: () => void
  onSearchOnline?: () => void
  onPreviewOnline?: () => void
  busy?: boolean
}

function ProgressMeter({
  label,
  owned,
  total,
  percentage,
  emphasize = false,
}: {
  label: string
  owned: number
  total: number
  percentage: number | null
  emphasize?: boolean
}) {
  const value = progressBarValue(percentage)
  return (
    <div className={`progress-inline${emphasize ? ' progress-inline--hero' : ''}`}>
      <div className="progress-inline__text">
        <span className="progress-inline__label">{label}</span>
        <span className="progress-inline__ratio">{formatProgressRatio(owned, total)}</span>
        <span className="progress-inline__pct">{formatProgressPercent(percentage)}</span>
      </div>
      <div
        className="progress-bar"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percentage == null ? undefined : value}
        aria-valuetext={
          percentage == null
            ? `${label}: ${owned} of ${total}, percentage unavailable`
            : `${label}: ${owned} of ${total}, ${percentage} percent`
        }
        aria-label={label}
      >
        <span className="progress-bar__fill" style={{ width: `${value}%` }} />
      </div>
    </div>
  )
}

function SubsetRow({ item }: { item: SubsetProgress }) {
  return (
    <div className="subset-row">
      <span className="subset-row__name">{item.name}</span>
      <span className="subset-row__ratio">
        {formatProgressRatio(item.owned, item.total)}
      </span>
    </div>
  )
}

/** Collapsed: owned subsets first, then remaining in checklist/source order. */
export function previewSubsets(
  subsets: SubsetProgress[],
  limit: number = COLLAPSED_SUBSET_LIMIT,
): SubsetProgress[] {
  if (subsets.length <= limit) return subsets
  const owned = subsets.filter((item) => item.owned > 0)
  const rest = subsets.filter((item) => item.owned <= 0)
  const picked: SubsetProgress[] = []
  for (const item of owned) {
    if (picked.length >= limit) break
    picked.push(item)
  }
  for (const item of rest) {
    if (picked.length >= limit) break
    picked.push(item)
  }
  return picked
}

/** Compact variant rows: Standard + active first, hide zero until expanded. */
export function previewVariants(
  variants: VariantProgressRow[],
  expanded: boolean,
  limit: number = COLLAPSED_VARIANT_LIMIT,
): VariantProgressRow[] {
  if (expanded) return variants
  const standard = variants.filter((v) => v.is_standard)
  const active = variants.filter((v) => !v.is_standard && v.active)
  const picked = [...standard, ...active]
  return picked.slice(0, Math.max(limit, standard.length))
}

function VariantGroupBlock({ group }: { group: VariantGroupProgress }) {
  const [expanded, setExpanded] = useState(false)
  const visible = previewVariants(group.variants, expanded)
  const hiddenCount = Math.max(group.variant_count - visible.length, 0)

  return (
    <div className="variant-group">
      <div className="variant-group__header">
        <span className="variant-group__name">{group.name}</span>
        {group.has_standard ? (
          <span className="variant-group__summary">
            {formatProgressRatio(group.standard_owned, group.entry_total)} standard
          </span>
        ) : (
          <span className="variant-group__summary">Versions</span>
        )}
      </div>
      {group.active_variant_count > 0 || expanded ? (
        <p className="muted variant-group__label">Variants</p>
      ) : null}
      <div className="subset-progress__list">
        {visible
          .filter((v) => expanded || v.is_standard || v.active)
          .map((item) => (
            <div className="subset-row" key={item.id}>
              <span className="subset-row__name">
                {expanded ? item.display_name || item.name : item.name}
              </span>
              <span className="subset-row__ratio">
                {formatProgressRatio(item.owned, item.total)}
              </span>
            </div>
          ))}
      </div>
      {group.variant_count > visible.length || (!expanded && hiddenCount > 0) ? (
        <button
          type="button"
          className="button button--ghost button--small subset-progress__toggle"
          onClick={() => setExpanded((open) => !open)}
        >
          {expanded
            ? 'Show fewer'
            : `Show all ${group.variant_count} variants`}
        </button>
      ) : group.active_variant_count > 0 && !expanded ? (
        <p className="muted">
          {group.active_variant_count} active variant
          {group.active_variant_count === 1 ? '' : 's'}
        </p>
      ) : null}
    </div>
  )
}

export function CollectionProgressSection({
  collection,
  progress,
  loading,
  error,
  onUploadChecklist,
  onSearchOnline,
  busy,
}: CollectionProgressSectionProps) {
  const [subsetsExpanded, setSubsetsExpanded] = useState(false)

  if (loading) {
    return (
      <section className="quiet-section" aria-label="Progress">
        <p className="muted">Loading progress…</p>
      </section>
    )
  }

  if (error) {
    return (
      <section className="quiet-section" aria-label="Progress">
        <p className="inline-error" role="alert">
          {error}
        </p>
      </section>
    )
  }

  if (!progress) return null

  if (!progress.checklist_imported || progress.collection_stats_only) {
    return (
      <section className="quiet-section" aria-label="Progress">
        <h2 className="quiet-section__title">Progress</h2>
        <p className="collection-progress__require">
          Upload a checklist to track completion for {collection.name}.
        </p>
        <div className="collection-progress__actions">
          {onUploadChecklist ? (
            <button
              type="button"
              className="button button--primary"
              disabled={busy}
              onClick={onUploadChecklist}
            >
              Import Set
            </button>
          ) : null}
          {onSearchOnline ? (
            <button
              type="button"
              className="button button--ghost"
              disabled={busy}
              onClick={onSearchOnline}
            >
              Find online
            </button>
          ) : null}
        </div>
        {progress.unique_owned_count > 0 ? (
          <p className="muted">
            {progress.unique_owned_count} card
            {progress.unique_owned_count === 1 ? '' : 's'} in this collection so far.
          </p>
        ) : null}
      </section>
    )
  }

  const full = progress.full_release
  const variantGroups = progress.variant_groups ?? []
  const subsets = (progress.subsets ?? []).filter((item) => item.total > 0)
  const needsToggle = subsets.length > COLLAPSED_SUBSET_LIMIT
  const visibleSubsets = subsetsExpanded
    ? subsets
    : previewSubsets(subsets, COLLAPSED_SUBSET_LIMIT)
  const base = progress.groups.base
  const showBaseFallback =
    variantGroups.length === 0 &&
    subsets.length === 0 &&
    base != null &&
    base.total > 0

  const categories = ['base', 'insert', 'autograph', 'other'] as const
  const byCategory = categories
    .map((cat) => ({
      key: cat,
      label:
        cat === 'base'
          ? 'Base Set'
          : cat === 'insert'
            ? 'Inserts'
            : cat === 'autograph'
              ? 'Autographs'
              : 'Other',
      groups: variantGroups.filter((g) => g.category === cat),
    }))
    .filter((bucket) => bucket.groups.length > 0)

  return (
    <section className="quiet-section" aria-label="Progress">
      <h2 className="quiet-section__title">Progress</h2>
      <ProgressMeter
        label={collection.name}
        owned={full.owned}
        total={full.total}
        percentage={full.percentage ?? progress.completion_percentage}
        emphasize
      />
      {showBaseFallback ? (
        <div className="progress-stack progress-stack--compact">
          <ProgressMeter
            label="Base"
            owned={base.owned}
            total={base.total}
            percentage={base.percentage}
          />
        </div>
      ) : null}
      {byCategory.length > 0 ? (
        <div className="subset-progress">
          {byCategory.map((bucket) => (
            <div key={bucket.key} className="variant-category">
              <h3 className="subset-progress__title">{bucket.label}</h3>
              {bucket.groups.map((group) => (
                <VariantGroupBlock key={group.id} group={group} />
              ))}
            </div>
          ))}
        </div>
      ) : subsets.length > 0 ? (
        <div className="subset-progress">
          <h3 className="subset-progress__title">By subset</h3>
          <div className="subset-progress__list">
            {visibleSubsets.map((item) => (
              <SubsetRow key={`${item.sort_order ?? 0}-${item.name}`} item={item} />
            ))}
          </div>
          {needsToggle ? (
            <button
              type="button"
              className="button button--ghost button--small subset-progress__toggle"
              onClick={() => setSubsetsExpanded((open) => !open)}
            >
              {subsetsExpanded
                ? 'Show fewer'
                : `Show all ${subsets.length} subsets`}
            </button>
          ) : null}
        </div>
      ) : null}
    </section>
  )
}
