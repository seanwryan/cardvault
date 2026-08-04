import { useEffect, useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { getCollectionTree, getProgressOverview } from '../api/collections'
import { getCardSightUsage } from '../api/integrations'
import { CollectionTreeNav } from '../components/CollectionTreeNav'
import type { CardSightUsage } from '../types/cardsightUsage'
import type { CollectionTreeNode } from '../types/collection'
import type { TrackedSetProgress } from '../types/collectionProgress'

const primaryNav = [
  { to: '/', label: 'Home', end: true },
  { to: '/collections', label: 'Collections', end: false },
  { to: '/cards', label: 'Cards', end: false },
]

const secondaryNav = [
  { to: '/catalog', label: 'Catalog' },
  { to: '/integrations', label: 'Integrations' },
  { to: '/usage', label: 'Usage' },
]

export function AppLayout() {
  const [navOpen, setNavOpen] = useState(false)
  const [tree, setTree] = useState<CollectionTreeNode[]>([])
  const [trackedSets, setTrackedSets] = useState<TrackedSetProgress[]>([])
  const [usage, setUsage] = useState<CardSightUsage | null>(null)

  async function refreshTreeAndProgress() {
    const [treeData, overview] = await Promise.all([
      getCollectionTree(),
      getProgressOverview().catch(() => null),
    ])
    setTree(treeData.collections)
    setTrackedSets(overview?.tracked_sets ?? [])
  }

  useEffect(() => {
    let cancelled = false

    async function loadTree() {
      try {
        await refreshTreeAndProgress()
      } catch {
        if (!cancelled) {
          setTree([])
          setTrackedSets([])
        }
      }
    }

    async function loadUsage() {
      try {
        const data = await getCardSightUsage()
        if (!cancelled) setUsage(data)
      } catch {
        if (!cancelled) setUsage(null)
      }
    }

    void loadTree()
    void loadUsage()

    const onFocus = () => {
      void loadTree()
      void loadUsage()
    }
    window.addEventListener('focus', onFocus)
    return () => {
      cancelled = true
      window.removeEventListener('focus', onFocus)
    }
  }, [])

  const showUsageWarning =
    Boolean(usage?.configured) &&
    (usage?.status === 'low' ||
      usage?.status === 'critical' ||
      usage?.status === 'exhausted')

  return (
    <div className={`app-shell${navOpen ? ' app-shell--nav-open' : ''}`}>
      <div
        className="app-shell__overlay"
        onClick={() => setNavOpen(false)}
        aria-hidden={!navOpen}
      />

      <aside className="sidebar">
        <div className="sidebar__brand">
          <span className="sidebar__mark" aria-hidden="true">
            CV
          </span>
          <div>
            <p className="sidebar__product">CardVault</p>
            <p className="sidebar__tagline">Personal collection</p>
          </div>
        </div>

        <nav id="primary-navigation" className="sidebar__nav" aria-label="Primary">
          {primaryNav.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                `sidebar__link${isActive ? ' sidebar__link--active' : ''}`
              }
              onClick={() => setNavOpen(false)}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>

        <CollectionTreeNav
          tree={tree}
          trackedSets={trackedSets}
          onNavigate={() => setNavOpen(false)}
        />

        <details className="sidebar__more">
          <summary>More</summary>
          <nav className="sidebar__nav sidebar__nav--secondary" aria-label="More">
            {secondaryNav.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `sidebar__link sidebar__link--quiet${
                    isActive ? ' sidebar__link--active' : ''
                  }`
                }
                onClick={() => setNavOpen(false)}
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
        </details>

        {showUsageWarning && usage ? (
          <div
            className={`sidebar__usage sidebar__usage--${usage.status}`}
            role="status"
          >
            <NavLink to="/usage" onClick={() => setNavOpen(false)}>
              <p className="sidebar__usage-label">Online lookups running low</p>
              <p className="sidebar__usage-value">
                {usage.calls_remaining} left
              </p>
            </NavLink>
          </div>
        ) : null}
      </aside>

      <div className="app-main">
        <header className="mobile-bar">
          <button
            type="button"
            className="mobile-bar__toggle"
            aria-expanded={navOpen}
            aria-controls="primary-navigation"
            onClick={() => setNavOpen((open) => !open)}
          >
            Menu
          </button>
          <p className="mobile-bar__brand">CardVault</p>
        </header>

        <main className="content">
          <Outlet
            context={{
              refreshCollectionTree: async () => {
                try {
                  await refreshTreeAndProgress()
                } catch {
                  const data = await getCollectionTree()
                  setTree(data.collections)
                }
              },
            }}
          />
        </main>
      </div>
    </div>
  )
}
