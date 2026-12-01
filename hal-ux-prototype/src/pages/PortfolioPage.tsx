import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  ArrowRight,
  Cable,
  ChartNoAxesCombined,
  Check,
  ChevronDown,
  Download,
  LayoutDashboard,
  Plus,
  Sparkles,
  Workflow,
  X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { PageHeader } from '../components/PageHeader'
import { StatusChip, gateTone, initiativeTone } from '../components/StatusChip'
import { ProgressBar } from '../components/ProgressBar'
import { Modal } from '../components/Modal'
import { useApp } from '../context/AppContext'
import { submitAppRequest } from '../mock/api'
import {
  appRequestTemplates,
  company,
  currentQuarter,
  departmentDemand,
  departments,
  initiatives,
  quarterLabels,
} from '../mock/data'
import type { AppRequest, Initiative } from '../types'
import { deptLabel, formatEuroThousands, initiativeStatusLabel } from '../lib/format'

const templateIcons: Record<string, LucideIcon> = {
  LayoutDashboard,
  Cable,
  Workflow,
  ChartNoAxesCombined,
}

const systems = ['Salesforce', 'SAP', 'Snowflake', 'Jira', 'Workday', 'ServiceNow']

export function PortfolioPage() {
  const navigate = useNavigate()
  const { openWithPrompt, notify } = useApp()
  const [searchParams, setSearchParams] = useSearchParams()
  const [departmentFilter, setDepartmentFilter] = useState<string>('all')
  const [selected, setSelected] = useState<Initiative | null>(null)
  const [requestOpen, setRequestOpen] = useState(false)
  const [requestStep, setRequestStep] = useState(0)
  const [template, setTemplate] = useState(0)
  const [submitted, setSubmitted] = useState<{ id: string; route: string } | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [form, setForm] = useState<AppRequest>({
    title: '',
    department: 'Customer Experience',
    outcome: '',
    systems: [],
    dataClass: 'Tier 2 · internal',
  })

  useEffect(() => {
    if (searchParams.get('request') === '1') {
      setRequestOpen(true)
      setSearchParams({}, { replace: true })
    }
  }, [searchParams, setSearchParams])

  const visibleDepartments = useMemo(
    () =>
      departmentFilter === 'all'
        ? departments
        : departments.filter((department) => department.id === departmentFilter),
    [departmentFilter],
  )

  const resetRequest = () => {
    setRequestOpen(false)
    setRequestStep(0)
    setTemplate(0)
    setSubmitted(null)
    setSubmitting(false)
    setForm({
      title: '',
      department: 'Customer Experience',
      outcome: '',
      systems: [],
      dataClass: 'Tier 2 · internal',
    })
  }

  const handleSubmit = async () => {
    if (!form.title.trim() || !form.outcome.trim() || submitting) return
    setSubmitting(true)
    const result = await submitAppRequest(form)
    setSubmitted(result)
    setRequestStep(2)
    setSubmitting(false)
    notify(`Request ${result.id} routed to governed intake.`)
  }

  const selectedTemplate = appRequestTemplates[template]

  return (
    <>
      <PageHeader
        eyebrow={`Portfolio & roadmap · ${company.quarter}`}
        title={
          <>
            A plan the whole company
            <br />
            can <em>see.</em>
          </>
        }
        description="Department-owned outcomes, one governed path to production. Change the lens, not the truth."
        actions={
          <>
            <button className="button button--ghost" onClick={() => notify('Portfolio snapshot exported as PDF.')}>
              <Download size={15} /> Export
            </button>
            <button className="button button--dark" onClick={() => setRequestOpen(true)}>
              <Plus size={16} /> Request an app
            </button>
          </>
        }
      />

      <section className="insight-strip">
        <span className="insight-strip__eye">
          <Sparkles size={16} />
        </span>
        <p>
          <strong>Junior's read:</strong> Operations is carrying two inflated workstreams and the Helix
          exception has a 6-day knock-on to partner certification. Moving the webhook hardening from Q1
          would protect both without new budget.
        </p>
        <button
          className="text-link"
          onClick={() => openWithPrompt('Model moving webhook hardening from Q1 to protect Helix certification')}
        >
          Test the scenario <ArrowRight size={14} />
        </button>
      </section>

      <section className="roadmap-panel">
        <header className="roadmap-toolbar">
          <div className="filter-row" role="group" aria-label="Filter by department">
            <button
              className={`filter-chip ${departmentFilter === 'all' ? 'is-active' : ''}`}
              onClick={() => setDepartmentFilter('all')}
            >
              All departments
            </button>
            {departments.map((department) => (
              <button
                className={`filter-chip ${departmentFilter === department.id ? 'is-active' : ''}`}
                key={department.id}
                onClick={() => setDepartmentFilter(department.id)}
              >
                <span className="filter-chip__dot" style={{ backgroundColor: department.color }} />
                {department.short}
              </button>
            ))}
          </div>
          <div className="roadmap-legend">
            <span>
              <i className="legend-dot legend-dot--success" /> On track
            </span>
            <span>
              <i className="legend-dot legend-dot--warning" /> At risk
            </span>
            <span>
              <i className="legend-dot legend-dot--danger" /> Blocked
            </span>
            <span>
              <i className="legend-dot legend-dot--info" /> Discovery
            </span>
            <button className="roadmap-quarter">
              {company.quarter} <ChevronDown size={13} />
            </button>
          </div>
        </header>

        <div className="roadmap-head">
          <span className="roadmap-head__label">Ownership</span>
          <div className="roadmap-head__quarters">
            {quarterLabels.map((quarter, index) => (
              <span
                className={`roadmap-quarter-label ${index === currentQuarter ? 'is-current' : ''}`}
                key={quarter}
              >
                {quarter}
                {index === currentQuarter && <i>now</i>}
              </span>
            ))}
          </div>
        </div>

        <div className="roadmap-body">
          {visibleDepartments.map((department) => {
            const departmentInitiatives = initiatives.filter(
              (initiative) => initiative.department === department.id,
            )
            return (
              <div className="roadmap-row" key={department.id}>
                <div className="roadmap-row__label">
                  <span className="dept-mark" style={{ backgroundColor: department.color }}>
                    {department.short}
                  </span>
                  <div>
                    <strong>{department.name}</strong>
                    <small>
                      {department.lead} · {department.people} people
                    </small>
                  </div>
                </div>
                <div className="roadmap-track">
                  {departmentInitiatives.map((initiative, index) => (
                    <button
                      className={`roadmap-chip roadmap-chip--${initiative.status}`}
                      key={initiative.id}
                      style={{
                        gridColumn: `${initiative.startQ + 1} / ${initiative.endQ + 2}`,
                        gridRow: `${index + 1}`,
                      }}
                      onClick={() => setSelected(initiative)}
                    >
                      <span className="roadmap-chip__top">
                        <span className="roadmap-chip__code">{initiative.code}</span>
                        <StatusChip tone={initiativeTone(initiative.status)} dot>
                          {initiativeStatusLabel(initiative.status)}
                        </StatusChip>
                      </span>
                      <span className="roadmap-chip__name">{initiative.name}</span>
                      <span className="roadmap-chip__meta">
                        <span>{initiative.progress}%</span>
                        <ProgressBar
                          value={initiative.progress}
                          tone={
                            initiative.status === 'blocked'
                              ? 'danger'
                              : initiative.status === 'at-risk'
                                ? 'warning'
                                : 'success'
                          }
                          thin
                        />
                        <span>{formatEuroThousands(initiative.value)}</span>
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )
          })}
        </div>

        <footer className="roadmap-footer">
          <span>
            <strong>{initiatives.length}</strong> initiatives ·{' '}
            <strong>{formatEuroThousands(initiatives.reduce((sum, item) => sum + item.value, 0))}</strong>{' '}
            expected value · <strong>3</strong> gates this week
          </span>
          <button className="text-link" onClick={() => setRequestOpen(true)}>
            Add work to the portfolio <Plus size={13} />
          </button>
        </footer>
      </section>

      <div className="portfolio-grid">
        <section className="card demand-card">
          <header className="card__header">
            <div>
              <p className="eyebrow">Self-serve, governed</p>
              <h2 className="card__title">Department demand</h2>
            </div>
            <span className="count-badge">38</span>
          </header>
          <div className="demand-list">
            {departmentDemand.map((item) => {
              const max = Math.max(...departmentDemand.map((entry) => entry.requests))
              return (
                <div className="demand-row" key={item.department}>
                  <span className="demand-row__name">{item.department}</span>
                  <div className="demand-row__track">
                    <span style={{ width: `${(item.requests / max) * 100}%` }} />
                  </div>
                  <span className="demand-row__numbers">
                    <strong>{item.requests}</strong>
                    <small>{item.inFlight} in flight</small>
                  </span>
                </div>
              )
            })}
          </div>
          <footer className="card__footer">
            <span>Every request starts in a sandbox with the same guardrails.</span>
            <button className="text-link" onClick={() => setRequestOpen(true)}>
              Open intake <ArrowRight size={14} />
            </button>
          </footer>
        </section>

        <section className="card path-card">
          <header className="card__header">
            <div>
              <p className="eyebrow">How work moves</p>
              <h2 className="card__title">Autonomy, earned</h2>
            </div>
            <StatusChip tone="success" dot>
              policy on
            </StatusChip>
          </header>
          <div className="path-steps">
            {[
              { num: '01', name: 'Discover', detail: 'Department + Junior shape the outcome', meta: 'self-serve' },
              { num: '02', name: 'Build', detail: 'AI and humans work in a sandbox', meta: 'guardian checks' },
              { num: '03', name: 'Prove', detail: 'Tests, evidence and security review', meta: 'automated' },
              { num: '04', name: 'Release', detail: 'IT approves the change, not the code', meta: 'policy gate' },
            ].map((step) => (
              <div className="path-step" key={step.num}>
                <span className="path-step__num">{step.num}</span>
                <span className="path-step__copy">
                  <strong>{step.name}</strong>
                  <small>{step.detail}</small>
                </span>
                <span className="path-step__meta">{step.meta}</span>
              </div>
            ))}
          </div>
          <footer className="card__footer">
            <span>72% of requests reach production without rework.</span>
            <button className="text-link" onClick={() => navigate('/governance')}>
              See the controls <ArrowRight size={14} />
            </button>
          </footer>
        </section>
      </div>

      <Modal
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        eyebrow={selected ? `${selected.code} · ${deptLabel(selected.department)}` : undefined}
        title={selected?.name ?? ''}
        size="lg"
        footer={
          selected && (
            <>
              <button className="button button--ghost" onClick={() => setSelected(null)}>
                Close
              </button>
              <button
                className="button button--dark"
                onClick={() => {
                  const name = selected.name
                  setSelected(null)
                  openWithPrompt(`What is the fastest path to green for ${name}?`)
                }}
              >
                <Sparkles size={15} /> Ask Junior
              </button>
            </>
          )
        }
      >
        {selected && (
          <div className="initiative-detail">
            <div className="initiative-detail__summary">
              <div>
                <p className="eyebrow">Outcome</p>
                <p>{selected.description}</p>
              </div>
              <div className="initiative-detail__status">
                <StatusChip tone={initiativeTone(selected.status)} dot>
                  {initiativeStatusLabel(selected.status)}
                </StatusChip>
                <strong>{selected.progress}%</strong>
                <small>delivery progress</small>
                <ProgressBar
                  value={selected.progress}
                  tone={selected.status === 'blocked' ? 'danger' : selected.status === 'at-risk' ? 'warning' : 'success'}
                />
              </div>
            </div>

            <div className="detail-stat-grid">
              <div>
                <span>Expected value</span>
                <strong>{formatEuroThousands(selected.value)}</strong>
              </div>
              <div>
                <span>Investment</span>
                <strong>{formatEuroThousands(selected.investment)}</strong>
              </div>
              <div>
                <span>ROI</span>
                <strong>{selected.roi}</strong>
              </div>
              <div>
                <span>Target</span>
                <strong>{selected.due}</strong>
              </div>
            </div>

            <div className="detail-columns">
              <section>
                <h3 className="detail-heading">Workstreams</h3>
                <div className="workstream-list">
                  {selected.workstreams.map((workstream) => (
                    <div className="workstream" key={workstream.name}>
                      <div>
                        <strong>{workstream.name}</strong>
                        <small>{workstream.owner}</small>
                      </div>
                      <span>{workstream.progress}%</span>
                      <ProgressBar value={workstream.progress} tone="accent" thin />
                    </div>
                  ))}
                </div>
              </section>
              <section>
                <h3 className="detail-heading">Governance</h3>
                <div className="gate-panel">
                  <div className="gate-panel__row">
                    <span>Current gate</span>
                    <StatusChip tone={gateTone(selected.gateStatus)}>{selected.gate}</StatusChip>
                  </div>
                  <div className="gate-panel__row">
                    <span>Next milestone</span>
                    <strong>{selected.nextMilestone}</strong>
                  </div>
                  <div className="gate-panel__risk">
                    <span>Open risks</span>
                    {selected.risks.map((risk) => (
                      <p key={risk}>{risk}</p>
                    ))}
                  </div>
                </div>
              </section>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={requestOpen}
        onClose={resetRequest}
        eyebrow="Governed intake · new request"
        title={requestStep === 2 ? 'Request routed' : 'What do you want to build?'}
        size="lg"
        footer={
          requestStep === 0 ? (
            <>
              <button className="button button--ghost" onClick={resetRequest}>
                Cancel
              </button>
              <button
                className="button button--dark"
                onClick={() => setRequestStep(1)}
                disabled={!selectedTemplate}
              >
                Continue <ArrowRight size={15} />
              </button>
            </>
          ) : requestStep === 1 ? (
            <>
              <button className="button button--ghost" onClick={() => setRequestStep(0)}>
                Back
              </button>
              <button
                className="button button--dark"
                onClick={() => void handleSubmit()}
                disabled={!form.title.trim() || !form.outcome.trim() || submitting}
              >
                {submitting ? 'Routing…' : 'Submit to intake'} <ArrowRight size={15} />
              </button>
            </>
          ) : (
            <button className="button button--dark" onClick={resetRequest}>
              Done
            </button>
          )
        }
      >
        {requestStep === 0 && (
          <div className="request-step">
            <p className="request-step__intro">
              Start with a certified pattern. Central IT guardrails are attached automatically, so the
              first review is about the outcome, not the plumbing.
            </p>
            <div className="template-grid">
              {appRequestTemplates.map((item, index) => {
                const Icon = templateIcons[item.icon] ?? LayoutDashboard
                return (
                  <button
                    className={`template-card ${template === index ? 'is-selected' : ''}`}
                    key={item.name}
                    onClick={() => setTemplate(index)}
                  >
                    <span className="template-card__icon">
                      <Icon size={18} />
                    </span>
                    <span className="template-card__copy">
                      <strong>{item.name}</strong>
                      <small>{item.description}</small>
                    </span>
                    {template === index && (
                      <span className="template-card__check">
                        <Check size={13} />
                      </span>
                    )}
                    <span className="template-card__guardrails">
                      {item.guardrails.map((guardrail) => (
                        <span key={guardrail}>{guardrail}</span>
                      ))}
                    </span>
                  </button>
                )
              })}
            </div>
          </div>
        )}

        {requestStep === 1 && (
          <div className="request-form">
            <div className="form-grid">
              <label className="field">
                <span>Request title</span>
                <input
                  value={form.title}
                  onChange={(event) => setForm({ ...form, title: event.target.value })}
                  placeholder="e.g. Supplier onboarding app"
                  autoFocus
                />
              </label>
              <label className="field">
                <span>Owning department</span>
                <select
                  value={form.department}
                  onChange={(event) => setForm({ ...form, department: event.target.value })}
                >
                  {departments.map((department) => (
                    <option key={department.id}>{department.name}</option>
                  ))}
                </select>
              </label>
            </div>
            <label className="field">
              <span>Outcome &amp; success measure</span>
              <textarea
                rows={3}
                value={form.outcome}
                onChange={(event) => setForm({ ...form, outcome: event.target.value })}
                placeholder="What changes for the business, and how will we know it worked?"
              />
            </label>
            <div className="form-grid">
              <div className="field">
                <span>Systems to connect</span>
                <div className="toggle-row">
                  {systems.map((system) => {
                    const active = form.systems.includes(system)
                    return (
                      <button
                        type="button"
                        key={system}
                        className={`toggle-chip ${active ? 'is-active' : ''}`}
                        onClick={() =>
                          setForm({
                            ...form,
                            systems: active
                              ? form.systems.filter((item) => item !== system)
                              : [...form.systems, system],
                          })
                        }
                      >
                        {system}
                      </button>
                    )
                  })}
                </div>
              </div>
              <label className="field">
                <span>Data classification</span>
                <select
                  value={form.dataClass}
                  onChange={(event) => setForm({ ...form, dataClass: event.target.value })}
                >
                  <option>Tier 1 · public</option>
                  <option>Tier 2 · internal</option>
                  <option>Tier 3 · confidential</option>
                  <option>Regulated · restricted</option>
                </select>
              </label>
            </div>

            <div className="attached-guardrails">
              <p className="eyebrow">Attached automatically</p>
              <div className="attached-guardrails__row">
                {selectedTemplate.guardrails.map((guardrail) => (
                  <StatusChip tone="success" key={guardrail}>
                    <Check size={12} /> {guardrail}
                  </StatusChip>
                ))}
              </div>
              <p>
                Junior will create the sandbox, draft the data contract and schedule the first review with
                Central IT. Nothing reaches production without the release gate.
              </p>
            </div>
          </div>
        )}

        {requestStep === 2 && submitted && (
          <div className="request-success">
            <span className="request-success__mark">
              <Check size={26} />
            </span>
            <h3>{submitted.id} is in governed intake.</h3>
            <p>
              Junior has opened a sandbox and attached the {selectedTemplate.name.toLowerCase()} guardrails.
              Daniel Okafor in Central IT owns the first review.
            </p>
            <div className="request-success__route">
              <span>Department</span>
              <ArrowRight size={13} />
              <span>Architecture review</span>
              <ArrowRight size={13} />
              <span>Sandbox</span>
              <ArrowRight size={13} />
              <span>Release gate</span>
            </div>
            <div className="request-success__note">
              <X size={14} />
              <span>No production credentials are created by this request.</span>
            </div>
          </div>
        )}
      </Modal>
    </>
  )
}
