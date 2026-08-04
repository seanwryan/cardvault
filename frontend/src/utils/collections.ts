import type { Collection, CollectionTreeNode } from '../types/collection'

export interface CollectionOption {
  id: string
  label: string
  depth: number
}

export function flattenCollectionTree(
  nodes: CollectionTreeNode[],
  prefix = '',
  depth = 0,
): CollectionOption[] {
  const options: CollectionOption[] = []
  for (const node of nodes) {
    const label = prefix ? `${prefix} / ${node.name}` : node.name
    options.push({ id: node.id, label, depth })
    options.push(...flattenCollectionTree(node.children, label, depth + 1))
  }
  return options
}

export function buildCollectionPath(
  collections: Collection[],
  collectionId: string,
): Collection[] {
  const byId = new Map(collections.map((item) => [item.id, item]))
  const path: Collection[] = []
  let current = byId.get(collectionId)

  while (current) {
    path.unshift(current)
    current = current.parent_id ? byId.get(current.parent_id) : undefined
  }

  return path
}

export function collectionLabel(
  collections: Collection[],
  collectionId: string | null | undefined,
): string {
  if (!collectionId) return 'Unfiled'
  const path = buildCollectionPath(collections, collectionId)
  if (path.length === 0) return 'Unknown collection'
  return path.map((item) => item.name).join(' / ')
}
