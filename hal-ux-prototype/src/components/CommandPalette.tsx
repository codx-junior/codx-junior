import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  Code2,
  Columns3,
  Compass,
  CornerDownLeft,
  FilePlus2,
  Route,
  Search,
  ServerCog,
  ShieldCheck,
  Sparkles,
  CalendarDays,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { useApp } from '../context/AppContext'
import { initiatives } from '../mock/data'

interface PaletteItem {
  id: string
  label: string
  hint: string
  group: string
  icon: LucideIcon
  run: () => void
}

interface CommandPaletteProps {
  open: boolean
  onClose: () => void
}

export function CommandPalette({ open, onClose }: CommandPaletteProps) {
  const navigate = useNavigate()
  const { openWithPrompt } = useApp()
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (!open) return
    setQuery('')
    setActive(0)
    document.body.classList.add('no-scroll')
    const timer = window.setTimeout(() => inputRef.current?.focus(), 40)
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => {
      window.clearTimeout(timer)
      window.removeEventListener('keydown', onKey)
      document.body.classList.remove('no-scroll')
    }
  }, [open, onClose])

  const items = useMemo<PaletteItem[]>(() => {
    const go = (route: string) => () => {
      navigate(route)
      onClose()
    }
    const ask = (prompt: string) => () => {
      openWithPrompt(prompt)
      onClose()
    }
    return [
      {
        id: 'go-briefing',
        label: 'Open the briefing',
        hint: 'Company · Executive',
        group: 'Navigate',
        icon: Compass,
        run: go('/'),
      },
      {
        id: 'go-portfolio',
        label: 'Open portfolio & roadmap',
        hint: 'Company · Department',
        group: 'Navigate',
        icon: Route,
        run: go('/portfolio'),
      },
      {
        id: 'go-delivery',
        label: 'Open delivery flow',
        hint: '8 tickets in flight',
        group: 'Navigate',
        icon: Columns3,
        run: go('/delivery'),
      },
      {
        id: 'go-governance',
        label: 'Open governance',
        hint: '3 decisions waiting',
        group: 'Navigate',
        icon: ShieldCheck,
        run: go('/governance'),
      },
      {
        id: 'go-operations',
        label: 'Open IT operations',
        hint: '1 SEV-2 incident',
        group: 'Navigate',
        icon: ServerCog,
        run: go('/operations'),
      },
      {
        id: 'go-studio',
        label: 'Open coworking studio',
        hint: 'ATL-142 live session',
        group: 'Navigate',
        icon: Code2,
        run: go('/studio'),
      },
      {
        id: 'go-meetings',
        label: 'Open meetings & decisions',
        hint: 'Q4 steering at 14:30',
        group: 'Navigate',
        icon: CalendarDays,
        run: go('/meetings'),
      },
      {
        id: 'request',
        label: 'Request a department app or connector',
        hint: 'Governed intake · 3 minutes',
        group: 'Act',
        icon: FilePlus2,
        run: go('/portfolio?request=1'),
      },
      {
        id: 'ask-helix',
        label: 'Why is Helix blocked?',
        hint: 'Ask Junior',
        group: 'Ask Junior',
        icon: Sparkles,
        run: ask('Why is Helix blocked?'),
      },
      {
        id: 'ask-cost',
        label: 'Where is our AI budget leaking?',
        hint: 'Ask Junior',
        group: 'Ask Junior',
        icon: Sparkles,
        run: ask('Where is our AI budget leaking?'),
      },
      {
        id: 'ask-board',
        label: 'Brief me for the board update',
        hint: 'Ask Junior',
        group: 'Ask Junior',
        icon: Sparkles,
        run: ask('Brief me for the board update'),
      },
      ...initiatives.slice(0, 4).map<PaletteItem>((initiative) => ({
        id: initiative.id,
        label: initiative.name,
        hint: `Initiative · ${initiative.owner}`,
        group: 'Initiatives',
        icon: Route,
        run: go('/portfolio'),
      })),
    ]
  }, [navigate, onClose, openWithPrompt])

  const filtered = useMemo(() => {
    if (!query.trim()) return items
    const q = query.toLowerCase()
    return items.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.hint.toLowerCase().includes(q) ||
        item.group.toLowerCase().includes(q),
    )
  }, [items, query])

  useEffect(() => {
    setActive(0)
  }, [query])

  if (!open) return null

  const groups = filtered.reduce<{ group: string; items: { item: PaletteItem; index: number }[] }[]>(
    (acc, item, index) => {
      const existing = acc.find((entry) => entry.group === item.group)
      if (existing) existing.items.push({ item, index })
      else acc.push({ group: item.group, items: [{ item, index }] })
      return acc
    },
    [],
  )

  return createPortal(
    <div className="command-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div className="command-palette" role="dialog" aria-modal="true" aria-label="Command palette">
        <div className="command-palette__search">
          <Search size={18} />
          <input
            ref={inputRef}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'ArrowDown') {
                event.preventDefault()
                setActive((current) => Math.min(current + 1, filtered.length - 1))
              }
              if (event.key === 'ArrowUp') {
                event.preventDefault()
                setActive((current) => Math.max(current - 1, 0))
              }
              if (event.key === 'Enter' && filtered[active]) {
                event.preventDefault()
                filtered[active].run()
              }
            }}
            placeholder="Ask Junior, jump to a surface, or request a build…"
            aria-label="Search commands"
          />
          <kbd>ESC</kbd>
        </div>

        <div className="command-palette__body">
          {filtered.length === 0 && (
            <div className="command-empty">
              <Search size={20} />
              <p>No match for “{query}”. Try asking Junior directly.</p>
              <button
                className="button button--dark"
                onClick={() => {
                  openWithPrompt(query)
                  onClose()
                }}
              >
                <Sparkles size={15} /> Ask Junior “{query.slice(0, 34)}{query.length > 34 ? '…' : ''}”
              </button>
            </div>
          )}

          {groups.map(({ group, items: groupItems }) => (
            <section className="command-group" key={group}>
              <p className="command-group__label">{group}</p>
              {groupItems.map(({ item, index }) => (
                <button
                  key={item.id}
                  className={`command-item ${active === index ? 'is-active' : ''}`}
                  onMouseEnter={() => setActive(index)}
                  onClick={item.run}
                >
                  <span className="command-item__icon">
                    <item.icon size={16} />
                  </span>
                  <span className="command-item__copy">
                    <strong>{item.label}</strong>
                    <small>{item.hint}</small>
                  </span>
                  <ArrowRight size={14} className="command-item__arrow" />
                </button>
              ))}
            </section>
          ))}
        </div>

        <footer className="command-palette__footer">
          <span>
            <kbd>↑</kbd> <kbd>↓</kbd> navigate
          </span>
          <span>
            <kbd>
              <CornerDownLeft size={11} />
            </kbd>{' '}
            open
          </span>
          <span className="command-palette__brand">
            <Sparkles size={12} /> Junior understands the whole company
          </span>
        </footer>
      </div>
    </div>,
    document.body,
  )
}
