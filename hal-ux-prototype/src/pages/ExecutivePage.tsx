import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  ArrowUpRight,
  CalendarDays,
  ChevronRight,
  CircleAlert,
  Clock3,
  FileText,
  Sparkles,
  TrendingDown,
  TrendingUp,
} from 'lucide-react'
import { PageHeader } from '../components/PageHeader'
import { StatusChip, riskTone } from '../components/StatusChip'
import { Sparkline } from '../components/Sparkline'
import { AvatarStack } from '../components/Avatar'
import { JuniorEye } from '../components/JuniorEye'
import { ProgressBar } from '../components/ProgressBar'
import { useApp } from '../context/AppContext'
import {
  company,
  costTrend,
  decisions,
  departments,
  incidents,
  initiatives,
  kpis,
  meetings,
} from '../mock/data'

const decisionIcon = {
  policy: 'POLICY',
  scope: 'SCOPE',
  release: 'RELEASE',
  budget: 'BUDGET',
}

export function ExecutivePage() {
  const navigate = useNavigate()
  const { openWithPrompt, notify } = useApp()
  const [selectedMonth, setSelectedMonth] = useState(costTrend.length - 1)
  const selected = costTrend[selectedMonth]
  const monthMax = Math.max(...costTrend.map((point) => point.value))
  const decisionCount = decisions.filter((decision) => decision.status === 'open').length
  const openIncidents = incidents.filter((incident) => incident.status !== 'Resolved')
  const upcomingMeetings = meetings.filter((meeting) => meeting.status !== 'past').slice(0, 3)

  return (
    <>
      <PageHeader
        eyebrow={`${company.asOf} · Monday briefing`}
        title={
          <>
            Good morning, <em>Elena</em>.
          </>
        }
        description="The portfolio is healthy. One policy exception and one scope decision are all that stand between Q4 and plan."
        meta={
          <span className="header-live">
            <span className="live-dot" /> live
          </span>
        }
        actions={
          <>
            <button
              className="button button--ghost"
              onClick={() => notify('Board pack draft created from the latest evidence.')}
            >
              <FileText size={15} /> Q4 board pack
            </button>
            <button className="button button--dark" onClick={() => openWithPrompt('Brief me for the board update')}>
              <Sparkles size={15} /> Ask Junior
            </button>
          </>
        }
      />

      <section className="junior-read" aria-label="Junior's read on the company">
        <div className="junior-read__glow" aria-hidden="true" />
        <div className="junior-read__main">
          <div className="junior-read__eyebrow">
            <span className="junior-read__label">
              <JuniorEye size="xs" /> Junior's read
            </span>
            <span className="junior-read__time">09:42 CET · 18 sources</span>
          </div>
          <h2>
            Delivery is accelerating.
            <br />
            <span>Value is concentrating.</span>
          </h2>
          <p>
            Atlas and Helix now carry <strong>71% of Q4 value</strong>. One governance exception and one
            scope call decide whether the quarter lands at 96% or 78% of plan. I have prepared both
            decisions with the evidence attached.
          </p>
          <div className="junior-read__actions">
            <button className="button button--light" onClick={() => navigate('/governance')}>
              Open the decision brief <ArrowRight size={15} />
            </button>
            <button className="text-link text-link--light" onClick={() => openWithPrompt('Why are these decisions urgent?')}>
              Ask a follow-up
            </button>
          </div>
        </div>

        <div className="junior-read__forecast">
          <div className="forecast__top">
            <span>Q4 value forecast</span>
            <span className="forecast__scenario">if approved today</span>
          </div>
          <div className="forecast__number">
            96<span>%</span>
          </div>
          <p>of plan</p>
          <div className="forecast__track">
            <span style={{ width: '96%' }} />
            <i>78% if delayed</i>
          </div>
          <div className="forecast__footer">
            <span>
              <strong>€2.4M</strong> annualised
            </span>
            <span>
              <strong>€640k</strong> at risk
            </span>
          </div>
        </div>
      </section>

      <section className="kpi-strip" aria-label="Company key metrics">
        {kpis.map((kpi) => (
          <article className="kpi-card" key={kpi.id}>
            <div className="kpi-card__top">
              <span>{kpi.label}</span>
              <span className={`kpi-card__delta kpi-card__delta--${kpi.direction}`}>
                {kpi.direction === 'down' ? <TrendingDown size={12} /> : <TrendingUp size={12} />}
                {kpi.delta}
              </span>
            </div>
            <div className="kpi-card__value">
              {kpi.value}
              <small>{kpi.unit}</small>
            </div>
            <div className="kpi-card__bottom">
              <span>{kpi.detail}</span>
              <Sparkline
                values={kpi.series}
                color={kpi.tone === 'positive' ? 'var(--success)' : 'var(--accent)'}
                width={70}
                height={24}
              />
            </div>
          </article>
        ))}
      </section>

      <div className="dashboard-grid">
        <section className="card value-card">
          <header className="card__header">
            <div>
              <p className="eyebrow">Value vs cost</p>
              <h2 className="card__title">Compounding, not just shipping</h2>
            </div>
            <div className="value-card__legend">
              <span>
                <i className="legend-bar" /> Value delivered
              </span>
              <span>
                <i className="legend-dot" /> AI run cost
              </span>
            </div>
          </header>

          <div className="value-card__summary">
            <div>
              <span className="value-card__big">€{selected.value}k</span>
              <span className="value-card__caption">value delivered · {selected.month}</span>
            </div>
            <StatusChip tone="success">€{selected.cost}k run cost · {(selected.value / selected.cost).toFixed(0)}× leverage</StatusChip>
          </div>

          <div className="bar-chart" role="img" aria-label="Value delivered and AI run cost from June to November">
            <div className="bar-chart__grid">
              <span>€500k</span>
              <span>€375k</span>
              <span>€250k</span>
              <span>€125k</span>
              <span>0</span>
            </div>
            <div className="bar-chart__plot">
              {costTrend.map((point, index) => (
                <button
                  key={point.month}
                  className={`bar-chart__column ${selectedMonth === index ? 'is-selected' : ''}`}
                  onClick={() => setSelectedMonth(index)}
                  aria-label={`${point.month}: €${point.value}k value, €${point.cost}k run cost`}
                >
                  <span className="bar-chart__cost">€{point.cost}k</span>
                  <span
                    className="bar-chart__bar"
                    style={{ height: `${(point.value / monthMax) * 100}%` }}
                  >
                    <span className="bar-chart__bar-fill" />
                  </span>
                  <span className="bar-chart__month">{point.month}</span>
                </button>
              ))}
            </div>
          </div>
          <footer className="card__footer">
            <span>Value is independently validated by Finance. AI cost includes all models, sandboxes and retries.</span>
            <button className="text-link" onClick={() => navigate('/portfolio')}>
              Open value model <ArrowRight size={14} />
            </button>
          </footer>
        </section>

        <section className="card decisions-card">
          <header className="card__header">
            <div>
              <p className="eyebrow">Needs your judgement</p>
              <h2 className="card__title">Decisions waiting</h2>
            </div>
            <span className="count-badge">{decisionCount}</span>
          </header>

          <div className="decision-list">
            {decisions.map((decision) => (
              <button className="decision-row" key={decision.id} onClick={() => navigate('/governance')}>
                <div className="decision-row__meta">
                  <span className={`decision-type decision-type--${decision.type}`}>
                    {decisionIcon[decision.type]}
                  </span>
                  <StatusChip tone={riskTone(decision.risk)}>{decision.risk} risk</StatusChip>
                  <span className="decision-row__due">
                    <Clock3 size={12} /> {decision.due}
                  </span>
                </div>
                <h3>{decision.title}</h3>
                <p>{decision.context}</p>
                <div className="decision-row__footer">
                  <span className="decision-row__impact">{decision.impact}</span>
                  <span className="decision-row__open">
                    Review <ChevronRight size={14} />
                  </span>
                </div>
              </button>
            ))}
          </div>

          <footer className="card__footer">
            <span className="muted">Every decision is evidence-linked and logged.</span>
            <button className="text-link" onClick={() => navigate('/governance')}>
              Decision queue <ArrowRight size={14} />
            </button>
          </footer>
        </section>

        <section className="card portfolio-card">
          <header className="card__header">
            <div>
              <p className="eyebrow">Portfolio pulse</p>
              <h2 className="card__title">Five departments, one plan</h2>
            </div>
            <button className="text-link" onClick={() => navigate('/portfolio')}>
              Open roadmap <ArrowRight size={14} />
            </button>
          </header>
          <div className="portfolio-list">
            {departments.map((department) => {
              const deptInitiatives = initiatives.filter((initiative) => initiative.department === department.id)
              const atRisk = deptInitiatives.filter((initiative) => initiative.status === 'at-risk' || initiative.status === 'blocked').length
              return (
                <button
                  className="portfolio-row"
                  key={department.id}
                  onClick={() => navigate('/portfolio')}
                >
                  <span className="portfolio-row__mark" style={{ backgroundColor: department.color }}>
                    {department.short}
                  </span>
                  <span className="portfolio-row__copy">
                    <strong>{department.name}</strong>
                    <small>
                      {department.lead} · {department.initiatives} initiatives
                    </small>
                  </span>
                  <span className="portfolio-row__value">
                    <strong>
                      {deptInitiatives.reduce((total, initiative) => total + initiative.value, 0) >= 1000
                        ? `€${(
                            deptInitiatives.reduce((total, initiative) => total + initiative.value, 0) / 1000
                          ).toFixed(1)}M`
                        : `€${deptInitiatives.reduce((total, initiative) => total + initiative.value, 0)}k`}
                    </strong>
                    <small>expected value</small>
                  </span>
                  <span className="portfolio-row__progress">
                    <ProgressBar
                      value={department.velocity}
                      tone={atRisk > 0 ? 'warning' : 'success'}
                      thin
                    />
                    <small>{department.velocity}% delivery confidence</small>
                  </span>
                  <span className="portfolio-row__status">
                    {atRisk > 0 ? (
                      <StatusChip tone="warning" dot>
                        {atRisk} at risk
                      </StatusChip>
                    ) : (
                      <StatusChip tone="success" dot>
                        on track
                      </StatusChip>
                    )}
                  </span>
                  <ChevronRight size={16} className="portfolio-row__chevron" />
                </button>
              )
            })}
          </div>
        </section>

        <div className="dashboard-stack">
          <section className="card incidents-card">
            <header className="card__header">
              <div>
                <p className="eyebrow">Production</p>
                <h2 className="card__title">Incidents &amp; risk</h2>
              </div>
              <StatusChip tone={openIncidents.length ? 'warning' : 'success'} dot>
                {openIncidents.length} open
              </StatusChip>
            </header>
            <div className="incident-list">
              {incidents.map((incident) => (
                <button className="incident-row" key={incident.id} onClick={() => navigate('/operations')}>
                  <span className={`severity severity--${incident.severity.toLowerCase()}`}>
                    {incident.severity}
                  </span>
                  <span className="incident-row__copy">
                    <strong>{incident.title}</strong>
                    <small>
                      {incident.impact} · {incident.started}
                    </small>
                  </span>
                  <StatusChip tone={incident.status === 'Monitoring' ? 'info' : 'warning'}>{incident.status}</StatusChip>
                </button>
              ))}
            </div>
            <footer className="card__footer card__footer--inset">
              <span className="security-note">
                <span className="live-dot" /> No critical governance findings · posture 94/100
              </span>
              <button className="icon-link" onClick={() => navigate('/operations')} aria-label="Open IT operations">
                <ArrowUpRight size={15} />
              </button>
            </footer>
          </section>

          <section className="card calendar-card">
            <header className="card__header">
              <div>
                <p className="eyebrow">The week</p>
                <h2 className="card__title">Meetings that decide</h2>
              </div>
              <CalendarDays size={17} className="muted-icon" />
            </header>
            <div className="week-list">
              {upcomingMeetings.map((meeting) => (
                <button
                  className={`week-row ${meeting.status === 'today' ? 'is-today' : ''}`}
                  key={meeting.id}
                  onClick={() => navigate('/meetings')}
                >
                  <span className="week-row__time">
                    <strong>{meeting.time}</strong>
                    <small>{meeting.when}</small>
                  </span>
                  <span className="week-row__copy">
                    <strong>{meeting.title}</strong>
                    <small>{meeting.duration} · {meeting.attendees.length} attendees</small>
                  </span>
                  <AvatarStack names={meeting.attendees} max={3} />
                </button>
              ))}
            </div>
            <footer className="card__footer card__footer--inset">
              <span className="muted">Junior will take minutes and open follow-ups.</span>
              <button className="text-link" onClick={() => openWithPrompt('Prepare me for the Q4 Portfolio Steering meeting')}>
                Prepare me <Sparkles size={13} />
              </button>
            </footer>
          </section>
        </div>
      </div>

      <div className="page-footnote">
        <CircleAlert size={14} />
        <span>
          Northstar operating envelope: autonomous changes are limited to sandbox and tier-2 services.
          Production, spend and external commitments require a human decision.
        </span>
      </div>
    </>
  )
}
