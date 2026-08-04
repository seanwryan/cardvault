import {
  useEffect,
  useId,
  useRef,
  useState,
  type ReactNode,
} from 'react'

export interface OverflowMenuItem {
  id: string
  label: string
  onSelect: () => void
  danger?: boolean
  disabled?: boolean
}

interface OverflowMenuProps {
  label?: string
  items: OverflowMenuItem[]
  align?: 'start' | 'end'
  triggerClassName?: string
  children?: ReactNode
}

export function OverflowMenu({
  label = 'More actions',
  items,
  align = 'end',
  triggerClassName = 'button button--ghost button--small',
  children,
}: OverflowMenuProps) {
  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement | null>(null)
  const menuId = useId()

  useEffect(() => {
    if (!open) return
    function onPointerDown(event: MouseEvent) {
      if (!rootRef.current?.contains(event.target as Node)) {
        setOpen(false)
      }
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('mousedown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open])

  if (items.length === 0) return null

  return (
    <div className={`overflow-menu${open ? ' overflow-menu--open' : ''}`} ref={rootRef}>
      <button
        type="button"
        className={triggerClassName}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={menuId}
        aria-label={label}
        onClick={() => setOpen((value) => !value)}
      >
        {children ?? '···'}
      </button>
      {open ? (
        <ul
          id={menuId}
          className={`overflow-menu__list overflow-menu__list--${align}`}
          role="menu"
        >
          {items.map((item) => (
            <li key={item.id} role="none">
              <button
                type="button"
                role="menuitem"
                className={`overflow-menu__item${
                  item.danger ? ' overflow-menu__item--danger' : ''
                }`}
                disabled={item.disabled}
                onClick={() => {
                  setOpen(false)
                  item.onSelect()
                }}
              >
                {item.label}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}
