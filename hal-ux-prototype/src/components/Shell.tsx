import { useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  ArrowUpRight,
  CalendarDays,
  Check,
  ChevronDown,
  Code2,
  Columns3,
  Command,
  Compass,
  LayoutGrid,
  Menu,
  Route,
  Search,
  ServerCog,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react'
import { company, roles } from '../mock/data'
import { useApp } from '../context/AppContext'
import { Avatar } from './Avatar'
import { JuniorEye } from './JuniorEye'
import { AssistantPanel } from './AssistantPanel'
import { CommandPalette } from './CommandPalette'
import { ToastViewport } from './ToastViewport'

const roleIcons = {
  Compass,
  Route,
  ShieldCheck,
  Code2,
} as const

const navGroups = [
  {
    label: 'Company',
    items: [
      { to: '/', label: 'Briefing', icon: Compass, end: true },
      { to: '/portfolio', label: 'Portfolio', icon: Route },
      { to: '/delivery', label: 'Delivery', icon: Columns3, badge: '8' },
      { to: '/meetings', label: 'Meetings', icon: CalendarDays },
    ],
  },
  {
    label: 'Control',
    items: [
      { to: '/governance', label: 'Governance', icon: ShieldCheck, badge: '3', attention: true },
      { to: '/operations', label: 'IT operations', icon: ServerCog, badge: '2' },
    ],
  },
  {
    label: 'Make',
    items: [{ to: '/studio', label: 'Coworking studio', icon: Code2 }],
  },
]

const pageTitles: Record<string, string> = {
  '/': 'Briefing',
  '/portfolio': 'Portfolio',
  '/delivery': 'Delivery',
  '/governance': 'Governance',
  '/operations': 'IT operations',
  '/studio': 'Coworking studio',
  '/meetings': 'Meetings',
}

function Sidebar() {
  const { setAssistantOpen } = useApp()
  return (
    <aside className="sidebar">
      <div className="sidebar__brand">
        <span className="brand__mark">
          <JuniorEye size="sm" />
        </span>
        <div className="brand__type">
          <span className="brand__word">JUNIOR</span>
          <span className="brand__sub">Company intelligence</span>
        </div>
      </div>

      <button className="workspace-switch" type="button">
        <span className="workspace-switch__mark">N</span>
        <span className="workspace-switch__copy">
          <strong>{company.name}</strong>
          <small>{company.descriptor}</small>
        </span>
        <ChevronDown size={14} className="workspace-switch__chevron" />
      </button>

      <nav className="sidebar__nav" aria-label="Main navigation">
        {navGroups.map((group) => (
          <div className="nav-group" key={group.label}>
            <p className="nav-group__label">{group.label}</p>
            {group.items.map((item) => (
              <NavLink
                to={item.to}
                end={'end' in item ? Boolean(item.end) : false}
                className={({ isActive }) => `nav-item ${isActive ? 'is-active' : ''}`}
                key={item.to}
              >
                <item.icon size={17} strokeWidth={1.7} />
                <span>{item.label}</span>
                {item.badge && (
                  <span className={`nav-badge ${'attention' in item && item.attention ? 'nav-badge--attention' : ''}`}>
                    {item.badge}
                  </span>
                )}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>

      <div className="sidebar__footer">
        <button className="sidebar-ask" onClick={() => setAssistantOpen(true)}>
          <span className="sidebar-ask__icon">
            <Sparkles size={15} />
          </span>
          <span>
            <strong>Ask Junior</strong>
            <small>3 decisions are waiting</small>
          </span>
          <ArrowUpRight size={15} className="sidebar-ask__arrow" />
        </button>

        <div className="sidebar__operator">
          <Avatar name={company.operator} size="sm" />
          <span>
            <strong>{company.operator}</strong>
            <small>{company.operatorRole}</small>
          </span>
          <button className="sidebar__more" aria-label="Account menu">
            <Menu size={16} />
          </button>
        </div>

        <div className="sidebar__status">
          <span className="live-dot" />
          <span>Junior online</span>
          <span className="sidebar__status-sep">·</span>
          <span>6 systems</span>
        </div>
      </div>
    </aside>
  )
}

function Topbar({
  onOpenSearch,
  onMobileMenu,
}: {
  onOpenSearch: () => void
  onMobileMenu: () => void
}) {
  const location = useLocation()
  const navigate = useNavigate()
  const [perspectiveOpen, setPerspectiveOpen] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)
  const currentTitle = pageTitles[location.pathname] ?? 'Northstar'
  const currentRole =
    roles.find((role) => role.route === location.pathname) ??
    (location.pathname === '/delivery' || location.pathname === '/meetings'
      ? roles.find((role) => role.id === 'department')
      : location.pathname === '/studio'
        ? roles.find((role) => role.id === 'developer')
        : location.pathname === '/operations'
          ? roles.find((role) => role.id === 'it')
          : roles.find((role) => role.id === 'executive'))!
  const PerspectiveIcon = roleIcons[currentRole.icon as keyof typeof roleIcons] ?? Compass

  useEffect(() => {
    const onClick = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setPerspectiveOpen(false)
      }
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])

  useEffect(() => {
    setPerspectiveOpen(false)
  }, [location.pathname])

  return (
    <header className="topbar">
      <div className="topbar__left">
        <button className="icon-button topbar__menu" onClick={onMobileMenu} aria-label="Open navigation">
          <Menu size={18} />
        </button>
        <div className="breadcrumb">
          <span className="breadcrumb__company">{company.name}</span>
          <span className="breadcrumb__slash">/</span>
          <strong className="breadcrumb__page">{currentTitle}</strong>
        </div>
      </div>

      <button className="topbar__search" onClick={onOpenSearch}>
        <Search size={15} />
        <span>Ask or search anything</span>
        <kbd>
          <Command size={11} /> K
        </kbd>
      </button>

      <div className="topbar__right">
        <span className="demo-pill">DEMO</span>
        <div className="system-pill">
          <span className="live-dot" />
          <span>All systems in policy</span>
        </div>
        <span className="topbar__date">30 Nov · W49</span>

        <div className="perspective" ref={menuRef}>
          <button
            className={`perspective__button ${perspectiveOpen ? 'is-open' : ''}`}
            onClick={() => setPerspectiveOpen((current) => !current)}
            aria-haspopup="menu"
            aria-expanded={perspectiveOpen}
          >
            <span className="perspective__icon">
              <PerspectiveIcon size={15} />
            </span>
            <span className="perspective__copy">
              <small>Perspective</small>
              <strong>{currentRole.name}</strong>
            </span>
            <ChevronDown size={14} />
          </button>

          {perspectiveOpen && (
            <div className="perspective-menu" role="menu">
              <div className="perspective-menu__head">
                <span>Switch lens</span>
                <small>Same company. Different altitude.</small>
              </div>
              {roles.map((role) => {
                const RoleIcon = roleIcons[role.icon as keyof typeof roleIcons] ?? Compass
                const active = role.id === currentRole.id
                return (
                  <button
                    key={role.id}
                    className={`perspective-item ${active ? 'is-active' : ''}`}
                    role="menuitem"
                    onClick={() => {
                      navigate(role.route)
                      setPerspectiveOpen(false)
                    }}
                  >
                    <span className="perspective-item__icon">
                      <RoleIcon size={16} />
                    </span>
                    <span className="perspective-item__copy">
                      <strong>
                        {role.name} <em>{role.short}</em>
                      </strong>
                      <small>{role.description}</small>
                    </span>
                    {active && <Check size={15} className="perspective-item__check" />}
                  </button>
                )
              })}
            </div>
          )}
        </div>

        <Avatar name={company.operator} size="sm" />
      </div>
    </header>
  )
}

function MobileMenu({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { setAssistantOpen } = useApp()
  if (!open) return null
  return (
    <div className="mobile-menu-backdrop" onClick={onClose}>
      <div className="mobile-menu" onClick={(event) => event.stopPropagation()}>
        <div className="mobile-menu__head">
          <span className="brand__word">JUNIOR</span>
          <button className="icon-button" onClick={onClose} aria-label="Close navigation">
            <X size={18} />
          </button>
        </div>
        <p className="eyebrow">{company.name}</p>
        <nav aria-label="Mobile navigation">
          {navGroups.flatMap((group) => group.items).map((item) => (
            <NavLink
              to={item.to}
              end={'end' in item ? Boolean(item.end) : false}
              className={({ isActive }) => `mobile-menu__link ${isActive ? 'is-active' : ''}`}
              onClick={onClose}
              key={item.to}
            >
              <item.icon size={18} />
              <span>{item.label}</span>
              {item.badge && <span className="nav-badge">{item.badge}</span>}
            </NavLink>
          ))}
        </nav>
        <button
          className="button button--accent mobile-menu__ask"
          onClick={() => {
            setAssistantOpen(true)
            onClose()
          }}
        >
          <Sparkles size={16} /> Ask Junior
        </button>
      </div>
    </div>
  )
}

function MobileNav() {
  const { setAssistantOpen } = useApp()
  return (
    <nav className="mobile-nav" aria-label="Primary mobile navigation">
      <NavLink to="/" end className={({ isActive }) => (isActive ? 'is-active' : '')}>
        <Compass size={19} />
        <span>Briefing</span>
      </NavLink>
      <NavLink to="/portfolio" className={({ isActive }) => (isActive ? 'is-active' : '')}>
        <Route size={19} />
        <span>Portfolio</span>
      </NavLink>
      <NavLink to="/governance" className={({ isActive }) => (isActive ? 'is-active' : '')}>
        <ShieldCheck size={19} />
        <span>Governance</span>
      </NavLink>
      <NavLink to="/studio" className={({ isActive }) => (isActive ? 'is-active' : '')}>
        <Code2 size={19} />
        <span>Studio</span>
      </NavLink>
      <button onClick={() => setAssistantOpen(true)}>
        <LayoutGrid size={19} />
        <span>Junior</span>
      </button>
    </nav>
  )
}

export function Shell() {
  const location = useLocation()
  const [searchOpen, setSearchOpen] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const { assistantOpen, setAssistantOpen } = useApp()

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setSearchOpen(true)
      }
      if (event.key === 'Escape' && !searchOpen) {
        setMobileMenuOpen(false)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [searchOpen])

  useEffect(() => {
    window.scrollTo({ top: 0 })
  }, [location.pathname])

  return (
    <div className={`app-shell ${assistantOpen ? 'assistant-open' : ''}`}>
      <Sidebar />
      <div className="app-main">
        <Topbar onOpenSearch={() => setSearchOpen(true)} onMobileMenu={() => setMobileMenuOpen(true)} />
        <main className="page" key={location.pathname}>
          <Outlet />
        </main>
      </div>

      {assistantOpen && (
        <button
          className="assistant-scrim"
          aria-label="Close Junior panel"
          onClick={() => setAssistantOpen(false)}
        />
      )}
      <AssistantPanel />
      <CommandPalette open={searchOpen} onClose={() => setSearchOpen(false)} />
      <MobileMenu open={mobileMenuOpen} onClose={() => setMobileMenuOpen(false)} />
      <MobileNav />
      <ToastViewport />
    </div>
  )
}
