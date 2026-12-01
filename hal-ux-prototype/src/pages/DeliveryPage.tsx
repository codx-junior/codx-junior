import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  Cable,
  Check,
  CircleAlert,
  Clock3,
  FlaskConical,
  KeyRound,
  Plus,
  Search,
  Sparkles,
  Wrench,
  X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { PageHeader } from '../components/PageHeader'
import { StatusChip, gateTone, priorityTone } from '../components/StatusChip'
import { AvatarStack } from '../components/Avatar'
import { Modal } from '../components/Modal'
import { useApp } from '../context/AppContext'
import { departments, tickets as seedTickets } from '../mock/data'
import type { Ticket } from '../types'
import {
  deptLabel,
  deptShort,
  gateLabel,
  ticketStageLabel,
} from '../lib/format'

const stages = [
  { id: 'intake', name: 'Intake', hint: 'Shape the outcome' },
  { id: 'build', name: 'Build', hint: 'Human + AI in the sandbox' },
  { id: 'verify', name: 'Verify', hint: 'Evidence, tests, guardians' },
  { id: 'release', name: 'Release', hint: 'Governed path to production' },
  { id: 'live', name: 'Live', hint: 'Observed outcomes' },
] as const

const typeIcons: Record<Ticket['type'], LucideIcon> = {
  feature: Sparkles,
  connector: Cable,
  fix: Wrench,
  access: KeyRound,
  experiment: FlaskConical,
}

export function DeliveryPage() {
  const navigate = useNavigate()
  const { openWithPrompt, notify } = useApp()
  const [boardTickets, setBoardTickets] = useState<Ticket[]>(seedTickets)
  const [selected, setSelected] = useState<Ticket | null>(null)
  const [filterDept, setFilterDept] = useState('all')
  const [attentionOnly, setAttentionOnly] = useState(false)
  const [query, setQuery] = useState('')
  const [createOpen, setCreateOpen] = useState(false)
  const [newTitle, setNewTitle] = useState('')
  const [newType, setNewType] = useState<Ticket['type']>('feature')
  const [newDept, setNewDept] = useState<Ticket['department']>('cx')
  const [newPriority, setNewPriority] = useState<Ticket['priority']>('P2')

  const visibleTickets = useMemo(
    () =>
      boardTickets.filter((ticket) => {
        if (filterDept !== 'all' && ticket.department !== filterDept) return false
        if (attentionOnly && ticket.gate !== 'blocked' && ticket.gate !== 'warning') return false
        if (query.trim()) {
          const q = query.toLowerCase()
          return (
            ticket.title.toLowerCase().includes(q) ||
            ticket.id.toLowerCase().includes(q) ||
            ticket.initiative.toLowerCase().includes(q)
          )
        }
        return true
      }),
    [boardTickets, filterDept, attentionOnly, query],
  )

  const blocked = boardTickets.filter((ticket) => ticket.gate === 'blocked').length
  const inFlight = boardTickets.filter((ticket) => ticket.stage !== 'live').length

  const advance = (ticket: Ticket) => {
    if (ticket.stage === 'release') {
      setSelected(null)
      navigate('/governance')
      notify('Release requires a governance decision. Opening the evidence bundle.', 'info')
      return
    }
    if (ticket.stage === 'live') return
    const nextStage = stages[stages.findIndex((stage) => stage.id === ticket.stage) + 1].id
    const updated = { ...ticket, stage: nextStage, updated: 'just now' }
    setBoardTickets((current) => current.map((item) => (item.id === ticket.id ? updated : item)))
    setSelected(updated)
    notify(`${ticket.id} moved to ${ticketStageLabel(nextStage)}.`)
  }

  const createTicket = () => {
    if (!newTitle.trim()) return
    const ticket: Ticket = {
      id: `${deptShort(newDept)}-${Math.floor(180 + Math.random() * 40)}`,
      title: newTitle.trim(),
      type: newType,
      department: newDept,
      initiative: 'Portfolio',
      stage: 'intake',
      priority: newPriority,
      owner: 'You',
      assignees: ['You', 'Junior'],
      updated: 'just now',
      due: 'This week',
      gate: 'pending',
      gateLabel: 'Intake review',
      acceptance: ['Outcome and success measure agreed', 'Data contract drafted', 'Sandbox created'],
      evidence: [],
      activity: [{ time: 'now', actor: 'You', text: 'Ticket created through the delivery flow.' }],
    }
    setBoardTickets((current) => [ticket, ...current])
    setCreateOpen(false)
    setNewTitle('')
    notify(`${ticket.id} created in governed intake.`)
  }

  return (
    <>
      <PageHeader
        eyebrow="Delivery flow · week 49"
        title={
          <>
            The work, with its
            <br />
            <em>evidence attached.</em>
          </>
        }
        description="Every ticket carries its acceptance criteria, guardian checks, security verdict and release evidence. No handoff is a promise."
        actions={
          <>
            <button className="button button--ghost" onClick={() => navigate('/governance')}>
              <CircleAlert size={15} /> {blocked} blocked
            </button>
            <button className="button button--dark" onClick={() => setCreateOpen(true)}>
              <Plus size={16} /> New ticket
            </button>
          </>
        }
      />

      <section className="delivery-metrics">
        <div className="delivery-metric">
          <span>In flight</span>
          <strong>{inFlight}</strong>
          <small>across 5 departments</small>
        </div>
        <div className="delivery-metric">
          <span>Median cycle time</span>
          <strong>8.4d</strong>
          <small className="trend-good">−1.8d this quarter</small>
        </div>
        <div className="delivery-metric">
          <span>First-pass gates</span>
          <strong>94%</strong>
          <small className="trend-good">+6 pts</small>
        </div>
        <div className="delivery-metric delivery-metric--attention">
          <span>Waiting on a human</span>
          <strong>3</strong>
          <small>1 policy · 1 scope · 1 access</small>
        </div>
      </section>

      <section className="board-panel">
        <header className="board-toolbar">
          <div className="filter-row" role="group" aria-label="Filter tickets by department">
            <button
              className={`filter-chip ${filterDept === 'all' ? 'is-active' : ''}`}
              onClick={() => setFilterDept('all')}
            >
              All departments
            </button>
            {departments.map((department) => (
              <button
                className={`filter-chip ${filterDept === department.id ? 'is-active' : ''}`}
                key={department.id}
                onClick={() => setFilterDept(department.id)}
              >
                {department.short}
              </button>
            ))}
          </div>
          <div className="board-toolbar__right">
            <button
              className={`attention-toggle ${attentionOnly ? 'is-active' : ''}`}
              onClick={() => setAttentionOnly((current) => !current)}
            >
              <span className="attention-toggle__dot" />
              Needs attention
            </button>
            <label className="board-search">
              <Search size={14} />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Filter tickets"
                aria-label="Filter tickets"
              />
              {query && (
                <button onClick={() => setQuery('')} aria-label="Clear filter">
                  <X size={13} />
                </button>
              )}
            </label>
          </div>
        </header>

        <div className="board">
          {stages.map((stage) => {
            const stageTickets = visibleTickets.filter((ticket) => ticket.stage === stage.id)
            return (
              <section className={`board-column board-column--${stage.id}`} key={stage.id}>
                <header className="board-column__head">
                  <div>
                    <h2>
                      {stage.name}
                      <span>{stageTickets.length}</span>
                    </h2>
                    <p>{stage.hint}</p>
                  </div>
                  {stage.id === 'intake' && (
                    <button className="board-column__add" onClick={() => setCreateOpen(true)} aria-label="New intake ticket">
                      <Plus size={15} />
                    </button>
                  )}
                </header>

                <div className="board-column__cards">
                  {stageTickets.map((ticket) => {
                    const TypeIcon = typeIcons[ticket.type]
                    return (
                      <button className="ticket-card" key={ticket.id} onClick={() => setSelected(ticket)}>
                        <span className="ticket-card__top">
                          <span className="ticket-card__id">
                            <TypeIcon size={13} /> {ticket.id}
                          </span>
                          <StatusChip tone={priorityTone(ticket.priority)}>{ticket.priority}</StatusChip>
                        </span>
                        <span className="ticket-card__title">{ticket.title}</span>
                        <span className="ticket-card__tags">
                          <span className="ticket-card__dept">{deptLabel(ticket.department)}</span>
                          <span>{ticket.initiative}</span>
                        </span>
                        <span className={`ticket-card__gate ticket-card__gate--${ticket.gate}`}>
                          {ticket.gate === 'passed' ? <Check size={12} /> : <CircleAlert size={12} />}
                          {ticket.gateLabel}
                        </span>
                        <span className="ticket-card__footer">
                          <AvatarStack names={ticket.assignees} max={2} size="sm" />
                          <span className="ticket-card__updated">
                            <Clock3 size={11} /> {ticket.updated}
                          </span>
                        </span>
                      </button>
                    )
                  })}

                  {stageTickets.length === 0 && (
                    <div className="board-empty">
                      <span>No tickets match this view.</span>
                    </div>
                  )}
                </div>
              </section>
            )
          })}
        </div>
        <footer className="board-footer">
          <span className="board-footer__hint">
            <Sparkles size={13} /> Junior keeps a live evidence bundle on every ticket.
          </span>
          <span>{visibleTickets.length} of {boardTickets.length} tickets shown</span>
        </footer>
      </section>

      <Modal
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        eyebrow={selected ? `${selected.id} · ${ticketStageLabel(selected.stage)}` : undefined}
        title={selected?.title ?? ''}
        size="lg"
        footer={
          selected && (
            <>
              <button className="button button--ghost" onClick={() => setSelected(null)}>
                Close
              </button>
              <button
                className="button button--ghost"
                onClick={() => {
                  const name = selected.title
                  setSelected(null)
                  openWithPrompt(`Give me the delivery summary for ${name}`)
                }}
              >
                <Sparkles size={15} /> Ask Junior
              </button>
              {selected.stage !== 'live' && (
                <button className="button button--dark" onClick={() => advance(selected)}>
                  {selected.stage === 'release' ? 'Open release gate' : `Move to ${ticketStageLabel(stages[stages.findIndex((stage) => stage.id === selected.stage) + 1].id)}`}
                  <ArrowRight size={15} />
                </button>
              )}
            </>
          )
        }
      >
        {selected && (
          <div className="ticket-detail">
            <div className="ticket-detail__meta">
              <StatusChip tone={priorityTone(selected.priority)}>{selected.priority}</StatusChip>
              <StatusChip tone={gateTone(selected.gate)}>{selected.gateLabel}</StatusChip>
              <span>{deptLabel(selected.department)}</span>
              <span>·</span>
              <span>{selected.initiative}</span>
              <span>·</span>
              <span>Due {selected.due}</span>
            </div>

            <div className="ticket-detail__grid">
              <section>
                <h3 className="detail-heading">Acceptance criteria</h3>
                <ul className="checklist">
                  {selected.acceptance.map((item) => (
                    <li key={item}>
                      <span className="checklist__box">
                        <Check size={11} />
                      </span>
                      {item}
                    </li>
                  ))}
                </ul>

                <h3 className="detail-heading">Evidence bundle</h3>
                <div className="evidence-list">
                  {selected.evidence.length ? (
                    selected.evidence.map((item) => (
                      <span key={item}>
                        <Check size={12} /> {item}
                      </span>
                    ))
                  ) : (
                    <p className="muted">Evidence is assembled as the ticket advances.</p>
                  )}
                </div>

                <h3 className="detail-heading">Activity</h3>
                <div className="activity-list">
                  {selected.activity.map((entry) => (
                    <div className="activity-row" key={`${entry.time}-${entry.text}`}>
                      <span className="activity-row__time">{entry.time}</span>
                      <span className="activity-row__dot" />
                      <div>
                        <strong>{entry.actor}</strong>
                        <p>{entry.text}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </section>

              <aside className="ticket-detail__side">
                <div className="side-panel">
                  <p className="eyebrow">Ownership</p>
                  <div className="owner-line">
                    <AvatarStack names={selected.assignees} max={3} size="md" />
                    <div>
                      <strong>{selected.owner}</strong>
                      <small>delivery owner</small>
                    </div>
                  </div>
                </div>
                <div className="side-panel">
                  <p className="eyebrow">Risk &amp; controls</p>
                  <div className="side-panel__row">
                    <span>Priority</span>
                    <StatusChip tone={priorityTone(selected.priority)}>{selected.priority}</StatusChip>
                  </div>
                  <div className="side-panel__row">
                    <span>Gate</span>
                    <StatusChip tone={gateTone(selected.gate)}>{gateLabel(selected.gate)}</StatusChip>
                  </div>
                  <div className="side-panel__row">
                    <span>Autonomy</span>
                    <StatusChip tone="info">sandbox only</StatusChip>
                  </div>
                  <p className="side-panel__note">
                    Production promotion requires {selected.department === 'ops' ? 'a policy exception and ' : ''}Central IT approval.
                  </p>
                </div>
                <button className="ticket-link" onClick={() => { setSelected(null); navigate('/studio') }}>
                  Open in coworking studio <ArrowRight size={14} />
                </button>
              </aside>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        eyebrow="Delivery intake"
        title="Create a ticket"
        footer={
          <>
            <button className="button button--ghost" onClick={() => setCreateOpen(false)}>
              Cancel
            </button>
            <button className="button button--dark" onClick={createTicket} disabled={!newTitle.trim()}>
              Create ticket <ArrowRight size={15} />
            </button>
          </>
        }
      >
        <div className="request-form">
          <label className="field">
            <span>What needs to change?</span>
            <input
              value={newTitle}
              onChange={(event) => setNewTitle(event.target.value)}
              placeholder="A clear outcome, not a task title"
              autoFocus
            />
          </label>
          <div className="form-grid">
            <label className="field">
              <span>Owning department</span>
              <select value={newDept} onChange={(event) => setNewDept(event.target.value as Ticket['department'])}>
                {departments.map((department) => (
                  <option value={department.id} key={department.id}>
                    {department.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Type</span>
              <select value={newType} onChange={(event) => setNewType(event.target.value as Ticket['type'])}>
                <option value="feature">Feature</option>
                <option value="connector">Connector</option>
                <option value="fix">Fix</option>
                <option value="access">Access</option>
                <option value="experiment">Experiment</option>
              </select>
            </label>
          </div>
          <div className="field">
            <span>Priority</span>
            <div className="toggle-row">
              {(['P1', 'P2', 'P3'] as Ticket['priority'][]).map((priority) => (
                <button
                  key={priority}
                  className={`toggle-chip ${newPriority === priority ? 'is-active' : ''}`}
                  onClick={() => setNewPriority(priority)}
                >
                  {priority}
                </button>
              ))}
            </div>
          </div>
          <div className="attached-guardrails">
            <p className="eyebrow">Default path</p>
            <div className="attached-guardrails__row">
              <StatusChip tone="info"><Check size={12} /> sandbox first</StatusChip>
              <StatusChip tone="info"><Check size={12} /> guardians attached</StatusChip>
              <StatusChip tone="info"><Check size={12} /> human release gate</StatusChip>
            </div>
          </div>
        </div>
      </Modal>

      <div className="page-footnote">
        <CircleAlert size={14} />
        <span>
          Board data is mocked for this prototype. In production every card is a real chat session with
          its test output, diff and security verdict attached.
        </span>
      </div>
    </>
  )
}
