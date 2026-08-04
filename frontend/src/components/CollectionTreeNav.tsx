import { useMemo, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import type { CollectionTreeNode } from '../types/collection'
import type { TrackedSetProgress } from '../types/collectionProgress'
import { compactSetProgressLabel } from '../utils/collectionProgress'
import { FolderIcon } from './FolderIcon'

interface CollectionTreeNavProps {
  tree: CollectionTreeNode[]
  trackedSets?: TrackedSetProgress[]
  onNavigate?: () => void
}

function TreeNode({
  node,
  depth,
  progressById,
  onNavigate,
}: {
  node: CollectionTreeNode
  depth: number
  progressById: Map<string, TrackedSetProgress>
  onNavigate?: () => void
}) {
  const [expanded, setExpanded] = useState(true)
  const hasChildren = node.children.length > 0
  const progress = progressById.get(node.id)
  const isSet = node.collection_type === 'set'

  return (
    <li>
      <div
        className="folder-tree__row"
        style={{ paddingLeft: `${0.35 + depth * 0.85}rem` }}
      >
        {hasChildren ? (
          <button
            type="button"
            className="folder-tree__toggle"
            aria-expanded={expanded}
            aria-label={expanded ? `Collapse ${node.name}` : `Expand ${node.name}`}
            onClick={() => setExpanded((value) => !value)}
          >
            {expanded ? '▾' : '▸'}
          </button>
        ) : (
          <span className="folder-tree__toggle folder-tree__toggle--spacer" />
        )}
        <NavLink
          to={`/collections/${node.id}`}
          className={({ isActive }) =>
            `folder-tree__link${isActive ? ' folder-tree__link--active' : ''}`
          }
          onClick={onNavigate}
        >
          <FolderIcon />
          <span className="folder-tree__name">{node.name}</span>
          {isSet && progress ? (
            <span className="folder-tree__progress" title="Base-set progress">
              {compactSetProgressLabel(progress, 'base')}
            </span>
          ) : (
            <span className="folder-tree__count">{node.direct_card_count}</span>
          )}
        </NavLink>
      </div>
      {hasChildren && expanded ? (
        <ul className="folder-tree__children">
          {node.children.map((child) => (
            <TreeNode
              key={child.id}
              node={child}
              depth={depth + 1}
              progressById={progressById}
              onNavigate={onNavigate}
            />
          ))}
        </ul>
      ) : null}
    </li>
  )
}

export function CollectionTreeNav({
  tree,
  trackedSets = [],
  onNavigate,
}: CollectionTreeNavProps) {
  const location = useLocation()
  const unfiledActive =
    location.pathname === '/cards' && location.search.includes('unfiled=true')
  const allCardsActive =
    location.pathname === '/cards' && !location.search.includes('unfiled=true')
  const progressById = useMemo(() => {
    const map = new Map<string, TrackedSetProgress>()
    for (const set of trackedSets) map.set(set.collection_id, set)
    return map
  }, [trackedSets])

  return (
    <div className="folder-tree">
      <p className="folder-tree__heading">Collections</p>
      <ul className="folder-tree__list">
        <li>
          <div className="folder-tree__row">
            <span className="folder-tree__toggle folder-tree__toggle--spacer" />
            <NavLink
              to="/cards"
              end
              className={() =>
                `folder-tree__link${allCardsActive ? ' folder-tree__link--active' : ''}`
              }
              onClick={onNavigate}
            >
              <FolderIcon />
              <span className="folder-tree__name">All Cards</span>
            </NavLink>
          </div>
        </li>
        <li>
          <div className="folder-tree__row">
            <span className="folder-tree__toggle folder-tree__toggle--spacer" />
            <NavLink
              to="/cards?unfiled=true"
              className={() =>
                `folder-tree__link${unfiledActive ? ' folder-tree__link--active' : ''}`
              }
              onClick={onNavigate}
            >
              <FolderIcon />
              <span className="folder-tree__name">Unfiled</span>
            </NavLink>
          </div>
        </li>
        {tree.map((node) => (
          <TreeNode
            key={node.id}
            node={node}
            depth={0}
            progressById={progressById}
            onNavigate={onNavigate}
          />
        ))}
      </ul>
    </div>
  )
}
